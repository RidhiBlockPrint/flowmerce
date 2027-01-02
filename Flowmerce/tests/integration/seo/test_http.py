"""End-to-end checks through the real HTTP stack in local operator mode.

There is no sign-in: a request from a loopback address acts as the local administrator, and a request from
anywhere else is refused (403) before any page or API is served, except the secret-protected workflow
webhook. The CSRF header, the server-side permission checks and the live-publishing safeguards still apply.

Starlette's TestClient reports its peer as "testclient", which is not a loopback address, so every client
here is built with an explicit peer address (tests/fixtures/seo.py: local_client, remote_client, make_client).
"""
import pytest
from starlette.requests import Request

from flowmerce.modules.seo import permissions
from flowmerce.modules.seo.app import bootstrap_admin, create_app
from flowmerce.modules.seo.auth import LOCAL_OPERATOR_PASSWORD_HASH, is_loopback_client, local_operator, verify_password
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, get, now, run
from flowmerce.modules.seo.util import sha256
from flowmerce.modules.shipping import api as shipping_api
from flowmerce.modules.shipping import mcf_send
from flowmerce.modules.sync.amazon_sp import AmazonError
from tests.fixtures.seo import PASSWORD, local_client, make_client, remote_client

H = {"X-Requested-With": "blog-ops"}
SECRET_MARKERS = ("shpat_", "private_key", "sk-ant", "password_hash", "admin_token")
WEBHOOK_SECRET = "test-webhook-secret-value"


@pytest.fixture(scope="module")
def app():
    return create_app()


def _count(table):
    return all_rows(f"SELECT COUNT(*) n FROM {table}")[0]["n"]


# ---------------- local operator ----------------

def test_local_client_needs_no_login(app, users):
    c = local_client(app)
    r = c.get("/api/auth/me")
    assert r.status_code == 200
    body = r.json()
    assert body["localOperator"] is True
    assert body["user"]["id"] == users["admin"]["id"] and body["user"]["role"] == "admin"
    assert set(body["permissions"]) == set(permissions.PERMISSIONS)   # administrator permissions
    assert "set-cookie" not in r.headers                              # no session is created
    assert c.get("/api/articles").status_code == 200                  # ordinary endpoints work without signing in
    assert c.get("/api/home").status_code == 200


@pytest.mark.parametrize(("setting", "pages_off"), [("", ["shippingProduction"]), ("off", ["shippingProduction"]),
                                                    ("on", [])])
def test_the_sidebar_is_told_which_pages_are_switched_off(app, monkeypatch, setting, pages_off):
    # Owner, 7 Dec 2026: In production stays out of the sidebar until SHIPPING_PRODUCTION_PAGE is on.
    monkeypatch.setenv("SHIPPING_PRODUCTION_PAGE", setting)
    monkeypatch.setenv("CRO_TEAM_TASKS", "on")
    monkeypatch.setenv("CRO_COMPETITORS", "on")
    monkeypatch.setenv("SHIPPING_ORDER_JOURNEY", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_AMAZON", "on")
    monkeypatch.setenv("CREATIVE_COMPETITOR_ADS", "on")
    monkeypatch.setenv("CREATIVE_VERSION_BRIEFS", "on")
    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    monkeypatch.setenv("CREATIVE_WINNERS", "on")
    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    monkeypatch.setenv("CREATIVE_REVIEWS", "on")
    monkeypatch.setenv("CREATIVE_GOOGLE", "on")
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", "on")
    monkeypatch.setenv("INSTAGRAM_SALES", "on")
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", "on")
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", "on")
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", "on")
    monkeypatch.setenv("INSTAGRAM_CONTENT_PAGE", "on")
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", "on")
    monkeypatch.setenv("CRO_CHECKOUT_WHY", "on")
    monkeypatch.setenv("SHIPPING_MCF_PAGE", "on")
    assert local_client(app).get("/api/auth/me").json()["pagesOff"] == pages_off


@pytest.mark.parametrize(("calendar", "sales", "hidden"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                           ("on", "on", False)])
def test_instagram_sales_shows_only_with_its_switch_and_the_calendar(app, monkeypatch, calendar, sales, hidden):
    # Owner, 18 Dec 2026: Instagram > Sales waits for INSTAGRAM_SALES, and the whole module for INSTAGRAM_CALENDAR.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_SALES", sales)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramSales" in pages_off) is hidden


@pytest.mark.parametrize(("calendar", "work", "today_stays"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                               ("on", "on", False)])
def test_work_takes_todays_place_only_with_its_switch_and_the_calendar(app, monkeypatch, calendar, work, today_stays):
    # Owner, 29 Dec 2026 (docs/plans/instagram-work-page.md): Today, and no Edit or Remove, until INSTAGRAM_WORK_PAGE.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_WORK_PAGE", work)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramWorkPage" in pages_off) is today_stays


@pytest.mark.parametrize(("calendar", "panel", "old_panel"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                              ("on", "on", False)])
def test_the_calmer_post_panel_shows_only_with_its_switch_and_the_calendar(app, monkeypatch, calendar, panel, old_panel):
    # Owner, 18 Dec 2026 (docs/plans/instagram-post-panel.md): a post opens on its current stage only once
    # INSTAGRAM_STAGE_PANEL is on; until then the screen keeps today's panel.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", panel)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramStagePanel" in pages_off) is old_panel


@pytest.mark.parametrize(("calendar", "look", "old_look"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                             ("on", "on", False)])
def test_the_new_instagram_look_shows_only_with_its_switch_and_the_calendar(app, monkeypatch, calendar, look, old_look):
    # Owner, 21 Dec 2026 (docs/plans/instagram-look.md): Today's plan card, format icons and step dots wait for
    # INSTAGRAM_NEW_LOOK; until then the pages keep today's look.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_NEW_LOOK", look)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramNewLook" in pages_off) is old_look


@pytest.mark.parametrize(("calendar", "content", "four_pages"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                                  ("on", "on", False)])
def test_the_content_board_shows_only_with_its_switch_and_the_calendar(app, monkeypatch, calendar, content, four_pages):
    # Owner, 21 Dec 2026 (docs/plans/instagram-content-board.md): Ideas, Scripting, Shoot & edit and Verification
    # become one Content page once INSTAGRAM_CONTENT_PAGE is on; until then the sidebar keeps the four pages.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_CONTENT_PAGE", content)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramContent" in pages_off) is four_pages


@pytest.mark.parametrize(("content", "engine", "hidden"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                           ("on", "on", False)])
def test_shoot_days_show_only_with_the_content_engine(app, monkeypatch, content, engine, hidden):
    # Owner, 22 Dec 2026 (docs/plans/instagram-content-planner-fixes.md, 3.4): Instagram > Shoot days has no switch of
    # its own; it waits for INSTAGRAM_CONTENT_ENGINE, which needs the Content page and the calmer post panel.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_STAGE_PANEL", "on")
    monkeypatch.setenv("INSTAGRAM_CONTENT_PAGE", content)
    monkeypatch.setenv("INSTAGRAM_CONTENT_ENGINE", engine)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramShootDays" in pages_off) is hidden


@pytest.mark.parametrize(("work", "gifts", "hidden"), [("on", "", True), ("on", "off", True), ("", "on", True),
                                                       ("on", "on", False)])
def test_gift_orders_show_only_with_their_switch_and_creator_work(app, monkeypatch, work, gifts, hidden):
    # Owner, 21 Dec 2026 (docs/plans/instagram-gift-orders.md): Instagram > Gift orders, test only, waits for
    # INSTAGRAM_GIFT_ORDERS, and needs INSTAGRAM_CREATOR_WORK because every gift belongs to a round.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", work)
    monkeypatch.setenv("INSTAGRAM_GIFT_ORDERS", gifts)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramGifts" in pages_off) is hidden


@pytest.mark.parametrize(("amazon", "results", "hidden"), [("on", "", True), ("", "on", True), ("on", "on", False)])
def test_gift_results_show_only_with_their_switch_and_real_gifts(app, monkeypatch, amazon, results, hidden):
    # Owner, 22 Dec 2026 (docs/plans/instagram-gift-go-live.md, part 4): what gifts cost and brought in waits for
    # INSTAGRAM_GIFT_RESULTS, and needs INSTAGRAM_GIFT_AMAZON because only real gifts have a cost.
    for name in ("CALENDAR", "CREATOR_WORK", "GIFT_ORDERS"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_AMAZON", amazon)
    monkeypatch.setenv("INSTAGRAM_GIFT_RESULTS", results)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramGiftResults" in pages_off) is hidden


@pytest.mark.parametrize(("setting", "mcf_off"), [("", False), ("on", False), ("off", True), ("OFF", True), ("0", True)])
def test_send_to_amazon_is_in_the_sidebar_unless_switched_off(app, monkeypatch, setting, mcf_off):
    # Owner, 18 Dec 2026: Shipping > Send to Amazon (MCF) is on by default; SHIPPING_MCF_PAGE=off takes it out.
    monkeypatch.setenv("SHIPPING_MCF_PAGE", setting)
    assert ("shippingMcf" in local_client(app).get("/api/auth/me").json()["pagesOff"]) is mcf_off


def test_send_to_amazon_refuses_when_switched_off_or_unconfirmed(app, monkeypatch):
    # A real MCF order costs money: the page switched off says so, the send refuses with SHIPPING_MCF_SEND=off, and
    # refuses without confirm while on (the default). None of these reach Amazon, Shopify or the database.
    monkeypatch.setenv("SHIPPING_MCF_PAGE", "off")
    c = local_client(app)
    assert c.get("/api/shipping/mcf").json() == {"enabled": False}
    monkeypatch.delenv("SHIPPING_MCF_PAGE", raising=False)
    monkeypatch.setenv("SHIPPING_MCF_SEND", "off")
    body = {"store": "RBP", "order": "#1", "speed": "Standard", "confirm": True}
    off = c.post("/api/shipping/mcf/send", json=body, headers=H)
    assert (off.status_code, off.json()["code"]) == (403, "switched_off")
    monkeypatch.delenv("SHIPPING_MCF_SEND", raising=False)
    unconfirmed = c.post("/api/shipping/mcf/send", json={**body, "confirm": False}, headers=H)
    assert (unconfirmed.status_code, unconfirmed.json()["code"]) == (400, "confirm_needed")


def test_a_send_amazon_refuses_leaves_no_address_in_the_audit_history(app, monkeypatch):
    # Owner, 23 Dec 2026: Amazon's text can repeat the customer's address; only the person sending may read it.
    def refused(*_args, **_kwargs):
        raise mcf_send._amazon_failed("order #1", AmazonError("create", 400, "12 Private Road is not valid", "InvalidInput"))

    monkeypatch.delenv("SHIPPING_MCF_SEND", raising=False)
    monkeypatch.setattr(shipping_api, "_mcf_client", lambda: None)
    monkeypatch.setattr(mcf_send, "send", refused)
    body = {"store": "RBP", "order": "#1", "speed": "Standard", "confirm": True}
    answer = local_client(app).post("/api/shipping/mcf/send", json=body, headers=H)
    assert answer.status_code == 502 and "12 Private Road" in answer.json()["error"]
    saved = get("SELECT * FROM audit_log WHERE action = 'shipping.mcf_send_failed' ORDER BY id DESC LIMIT 1")
    assert "Private Road" not in str(dict(saved))
    assert saved["summary"] == "MCF send of #1 refused: Amazon 400 InvalidInput"


@pytest.mark.parametrize(("setting", "card_off"), [("", True), ("off", True), ("on", False)])
def test_the_screen_is_told_whether_why_checkouts_are_left_is_on(app, monkeypatch, setting, card_off):
    # Owner, 17 Dec 2026: the Cart & checkout card "Why checkouts are left" waits for CRO_CHECKOUT_WHY.
    monkeypatch.setenv("CRO_CHECKOUT_WHY", setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("croCheckoutWhy" in pages_off) is card_off


@pytest.mark.parametrize(("setting", "briefs_off"), [("", True), ("off", True), ("on", False)])
def test_video_and_static_briefs_leave_the_sidebar_while_switched_off(app, monkeypatch, setting, briefs_off):
    # Owner, 14 Dec 2026: Video and Static briefs showed in the sidebar with CREATIVE_VERSION_BRIEFS off, then
    # opened a "switched off" note. Now the sidebar leaves both out until the switch is on.
    monkeypatch.setenv("CREATIVE_VERSION_BRIEFS", setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("creativeBriefs" in pages_off) is briefs_off


@pytest.mark.parametrize(("setting", "creators_off"), [("", True), ("off", True), ("on", False)])
def test_my_creatives_leaves_the_sidebar_while_off(app, monkeypatch, setting, creators_off):
    # Owner, 14 Dec 2026: Creative > My creatives is behind CREATIVE_CREATORS, off by default.
    monkeypatch.setenv("CREATIVE_CREATORS", setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("creativeCreators" in pages_off) is creators_off


@pytest.mark.parametrize(("setting", "instagram_off"), [("", True), ("off", True), ("on", False)])
def test_instagram_leaves_the_sidebar_while_off(app, monkeypatch, setting, instagram_off):
    # Owner, 17 Dec 2026: the Instagram module is behind INSTAGRAM_CALENDAR, off by default.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramCalendar" in pages_off) is instagram_off


@pytest.mark.parametrize(
    ("calendar", "creator_work", "creators_off"),
    [("on", "", True), ("on", "off", True), ("on", "on", False), ("", "on", True)],
)
def test_instagram_creators_leave_the_sidebar_while_off(app, monkeypatch, calendar, creator_work, creators_off):
    # Owner, 17 Dec 2026: Creators and Collaborations are behind INSTAGRAM_CREATOR_WORK, off by default, and only
    # inside the Instagram module, so they also stay out while INSTAGRAM_CALENDAR is off.
    monkeypatch.setenv("INSTAGRAM_CALENDAR", calendar)
    monkeypatch.setenv("INSTAGRAM_CREATOR_WORK", creator_work)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("instagramCreatorWork" in pages_off) is creators_off


@pytest.mark.parametrize(("setting", "journey_off"), [("", True), ("off", True), ("on", False)])
def test_the_screen_is_told_whether_the_order_desk_is_on(app, monkeypatch, setting, journey_off):
    # Owner, 12 Dec 2026: the order panel for unsent orders, Delivered and the order search wait for SHIPPING_ORDER_JOURNEY.
    monkeypatch.setenv("SHIPPING_ORDER_JOURNEY", setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert ("shippingJourney" in pages_off) is journey_off


@pytest.mark.parametrize(("setting", "gifts_off"), [("", True), ("off", True), ("on", False)])
def test_shippings_gift_items_filter_follows_the_gift_orders_amazon_switch(app, monkeypatch, setting, gifts_off):
    # Owner, 22 Dec 2026: Shipments > Gift items shows only while real gifts can exist (INSTAGRAM_GIFT_AMAZON).
    for name in ("CALENDAR", "CREATOR_WORK", "GIFT_ORDERS"):
        monkeypatch.setenv(f"INSTAGRAM_{name}", "on")
    monkeypatch.setenv("INSTAGRAM_GIFT_AMAZON", setting)
    assert ("shippingGifts" in local_client(app).get("/api/auth/me").json()["pagesOff"]) is gifts_off


@pytest.mark.parametrize("setting", ["", "on", "off"])
def test_no_ads_page_is_switched_off_whatever_the_old_settings_say(app, monkeypatch, setting):
    # Owner, 11 Dec 2026: Today replaced the pages ADS_BUYER_PLAN, ADS_TODAY and ADS_ACTION_CHECKS used to
    # switch, and those settings now do nothing, even if one is left in an .env.
    for name in ("ADS_BUYER_PLAN", "ADS_TODAY", "ADS_ACTION_CHECKS"):
        monkeypatch.setenv(name, setting)
    pages_off = local_client(app).get("/api/auth/me").json()["pagesOff"]
    assert not [n for n in pages_off if n.startswith("ads")]


@pytest.mark.parametrize(("setting", "tasks_off"), [("", True), ("off", True), ("on", False)])
def test_the_sidebar_is_told_whether_cro_team_tasks_are_on(app, monkeypatch, setting, tasks_off):
    # Managers' request, 10 Dec 2026: the Team tasks page stays out of the sidebar until CRO_TEAM_TASKS is on.
    monkeypatch.setenv("CRO_TEAM_TASKS", setting)
    assert ("croTeamTasks" in local_client(app).get("/api/auth/me").json()["pagesOff"]) is tasks_off


def test_permission_checks_still_run_for_the_operator(app, monkeypatch):
    monkeypatch.setitem(permissions.ROLE_PERMS, "admin", ["audit:view"])
    assert local_client(app).get("/api/articles").status_code == 403


# ---------------- local-only boundary ----------------

@pytest.mark.parametrize("path", [
    "/", "/login", "/seo", "/assets/app.js", "/favicon.svg",
    "/api/auth/me", "/api/articles", "/api/home", "/api/users", "/api/docs", "/api/openapi.json",
])
def test_remote_client_is_refused_for_the_dashboard_and_every_ordinary_api_path(app, path):
    r = remote_client(app).get(path)
    assert r.status_code == 403
    assert r.json()["code"] == "local_only"


def test_remote_mutations_are_refused_and_change_nothing(app):
    before = _count("articles")
    r = remote_client(app).post("/api/articles", json={"brand_id": "ridhi", "title": "from elsewhere"}, headers=H)
    assert r.status_code == 403 and r.json()["code"] == "local_only"
    assert _count("articles") == before


@pytest.mark.parametrize(("peer", "expected"), [
    (("127.0.0.1", 50000), 200),
    (("::1", 50000), 200),
    (("::ffff:127.0.0.1", 50000), 200),
    (("10.0.0.5", 50000), 403),
    (("8.8.8.8", 50000), 403),
    (("fe80::1", 50000), 403),
    (("testclient", 50000), 403),     # the test client's default peer is not an IP address: fail closed
    (("not-an-ip", 50000), 403),
    (("", 50000), 403),
])
def test_only_loopback_peers_are_local(app, peer, expected):
    assert make_client(app, peer).get("/api/auth/me").status_code == expected


def test_a_missing_client_address_fails_closed():
    scope = {"type": "http", "method": "GET", "path": "/", "headers": [], "query_string": b"", "client": None}
    assert is_loopback_client(Request(scope)) is False


def test_forwarded_headers_never_make_a_remote_client_local(app):
    headers = {"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1", "Forwarded": "for=127.0.0.1"}
    r = remote_client(app).get("/api/auth/me", headers=headers)
    assert r.status_code == 403 and r.json()["code"] == "local_only"


# ---------------- obsolete sign-in endpoints ----------------

def test_login_and_password_endpoints_do_not_verify_or_change_credentials(app, users):
    c = local_client(app)

    def snapshot():
        return all_rows("SELECT id, password_hash, last_login_at FROM users ORDER BY id"), _count("sessions")

    before = snapshot()
    right = c.post("/api/auth/login", json={"email": "admin@test.local", "password": PASSWORD}, headers=H)
    wrong = c.post("/api/auth/login", json={"email": "admin@test.local", "password": "nope nope nope"}, headers=H)
    for r in (right, wrong):                       # both answer the same: nothing is checked
        assert r.status_code == 410 and r.json()["code"] == "login_disabled"
        assert "set-cookie" not in r.headers
    changed = c.post("/api/auth/password", json={"current": PASSWORD, "next": "a brand new password 1"}, headers=H)
    assert changed.status_code == 410 and changed.json()["code"] == "password_disabled"
    assert snapshot() == before                    # no hash changed, no login recorded, no session created


def test_logout_is_harmless_and_deletes_no_session_record(app, users):
    token = "leftover-cookie-token"
    run("INSERT INTO sessions (id, user_id, created_at, expires_at) VALUES (?,?,?,?)",
        sha256(token), users["admin"]["id"], now(), "2999-01-01T00:00:00.000Z")
    try:
        c = local_client(app)
        c.cookies.set("bo_session", token)
        assert c.post("/api/auth/logout", headers=H).json() == {"ok": True}
        assert get("SELECT 1 FROM sessions WHERE id = ?", sha256(token)) is not None
    finally:
        run("DELETE FROM sessions WHERE id = ?", sha256(token))


# ---------------- workflow webhook (the one external path) ----------------

def test_webhook_is_reachable_from_other_computers_and_checks_its_own_secret(app, monkeypatch):
    monkeypatch.setattr(config, "workflow_webhook_secret", WEBHOOK_SECRET)
    runs_before = _count("workflow_runs")
    r = remote_client(app)                         # no CSRF header and no sign-in: the webhook needs neither
    assert r.post("/api/hooks/workflow", json={}).status_code == 401
    wrong = r.post("/api/hooks/workflow", json={}, headers={"X-Workflow-Secret": "wrong"})
    assert wrong.status_code == 401 and "Bad secret" in wrong.text
    # With the right secret the request is accepted for processing; this body is rejected before anything is written.
    ok = r.post("/api/hooks/workflow", json={"brand": "nope", "stage": "x"}, headers={"X-Workflow-Secret": WEBHOOK_SECRET})
    assert ok.status_code == 400
    assert _count("workflow_runs") == runs_before


def test_webhook_is_off_without_a_configured_secret(app, monkeypatch):
    monkeypatch.setattr(config, "workflow_webhook_secret", "")
    assert remote_client(app).post("/api/hooks/workflow", json={}).status_code == 404


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/api/hooks/workflow"),
    ("PUT", "/api/hooks/workflow"),
    ("POST", "/api/hooks/workflow/"),
    ("POST", "/api/hooks/other"),
    ("POST", "/api/hooks"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/articles"),
])
def test_no_other_path_or_method_is_exempt_from_the_local_only_rule(app, monkeypatch, method, path):
    monkeypatch.setattr(config, "workflow_webhook_secret", WEBHOOK_SECRET)
    r = remote_client(app).request(method, path, json={}, headers={"X-Workflow-Secret": WEBHOOK_SECRET, **H})
    assert r.status_code == 403 and r.json()["code"] == "local_only"


# ---------------- CSRF, secrets, publishing safeguards ----------------

def test_csrf_header_still_required_for_ordinary_mutating_requests(app):
    c = local_client(app)
    before = _count("articles")
    for r in (c.post("/api/articles", json={"brand_id": "ridhi", "title": "x"}), c.patch("/api/articles/1", json={"title": "x"})):
        assert r.status_code == 403 and r.json()["code"] == "csrf"
    assert _count("articles") == before
    assert c.get("/api/articles").status_code == 200   # safe methods need no header


def test_responses_expose_no_secrets(app, monkeypatch):
    monkeypatch.setattr(config, "workflow_webhook_secret", WEBHOOK_SECRET)
    c = local_client(app)
    for path in ("/api/auth/me", "/api/brands", "/api/users", "/api/integrations", "/api/home"):
        r = c.get(path)
        assert r.status_code == 200, path
        for marker in (*SECRET_MARKERS, WEBHOOK_SECRET):
            assert marker not in r.text, (path, marker)
    assert len(c.get("/api/auth/me").json()["brands"]) == 2


@pytest.fixture
def pending_publish(users):
    ts = now()
    aid = run("""INSERT INTO articles (brand_id, title, handle, status, content_hash, approved_hash, created_at, updated_at)
                 VALUES ('ridhi', 'Safeguard test', 'safeguard-test', 'publish_requested', 'h1', 'h1', ?, ?)""", ts, ts).last_id
    rid = run("""INSERT INTO publish_requests (article_id, brand_id, mode, content_hash, version, status, requested_by, requested_at)
                 VALUES (?, 'ridhi', 'publish_now', 'h1', 1, 'pending', ?, ?)""", aid, users["seo_manager"]["id"], ts).last_id
    yield aid, rid
    run("DELETE FROM publish_requests WHERE id = ?", rid)
    run("DELETE FROM articles WHERE id = ?", aid)


def test_live_publishing_safeguards_still_apply(app, pending_publish):
    aid, rid = pending_publish
    assert config.allow_live_publish is False
    c = local_client(app)
    wrong = c.post(f"/api/publish-requests/{rid}/authorize", json={"confirm": "yes"}, headers=H)
    assert wrong.status_code == 400 and wrong.json()["code"] == "confirmation_required"
    right = c.post(f"/api/publish-requests/{rid}/authorize", json={"confirm": "PUBLISH"}, headers=H)
    assert right.status_code == 423 and right.json()["code"] == "publishing_disabled"   # ALLOW_LIVE_PUBLISH is off
    assert get("SELECT status FROM publish_requests WHERE id = ?", rid)["status"] == "pending"
    assert get("SELECT shopify_published FROM articles WHERE id = ?", aid)["shopify_published"] == 0


# ---------------- first-run bootstrap ----------------

def test_bootstrap_creates_an_operator_record_even_when_other_users_exist(app, users, tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", tmp_path)
    monkeypatch.setattr(config, "admin_password", "this-password-must-be-ignored")
    before = all_rows("SELECT * FROM users ORDER BY id")
    run("UPDATE users SET active = 0 WHERE role = 'admin'")        # no active administrator, other users remain
    created = None
    try:
        bootstrap_admin()
        created = get("SELECT * FROM users WHERE role = 'admin' AND active = 1")
        assert created is not None and created["id"] not in {u["id"] for u in before}
        assert created["password_hash"] == LOCAL_OPERATOR_PASSWORD_HASH
        assert not verify_password("this-password-must-be-ignored", created["password_hash"])
        assert list(tmp_path.iterdir()) == []                      # no initial-admin.txt, no password written anywhere
        assert local_operator()["id"] == created["id"]
        for u in before:                                            # every existing record is untouched (except the admin flag set above)
            now_row = get("SELECT * FROM users WHERE id = ?", u["id"])
            assert now_row == {**u, "active": 0} if u["role"] == "admin" else now_row == u
    finally:
        if created:
            run("DELETE FROM users WHERE id = ?", created["id"])
        run("UPDATE users SET active = 1 WHERE id = ?", users["admin"]["id"])
    assert local_operator()["id"] == users["admin"]["id"]


def test_bootstrap_does_not_touch_an_existing_record_that_holds_the_default_email(app, users, monkeypatch):
    monkeypatch.setattr(config, "admin_email", "")
    taken = run("INSERT INTO users (email, name, role, password_hash, created_at, active) VALUES (?,?,?,?,?,0)",
                "admin@blog-ops.local", "Old default", "reviewer", "scrypt$1$x$y", now()).last_id
    run("UPDATE users SET active = 0 WHERE role = 'admin'")
    created = None
    try:
        bootstrap_admin()
        created = get("SELECT * FROM users WHERE role = 'admin' AND active = 1")
        assert created["email"] == "local-operator@flowmerce.local"
        old = get("SELECT * FROM users WHERE id = ?", taken)
        assert old["role"] == "reviewer" and old["active"] == 0 and old["name"] == "Old default"
    finally:
        if created:
            run("DELETE FROM users WHERE id = ?", created["id"])
        run("DELETE FROM users WHERE id = ?", taken)
        run("UPDATE users SET active = 1 WHERE id = ?", users["admin"]["id"])


# ---------------- article scorecard (owner, 10 Dec 2026) ----------------

def test_the_scorecard_routes_answer_locally_and_refuse_other_computers(app, users):
    c = local_client(app)
    listing = c.get("/api/analytics/scorecards?brand=ridhi&from=2026-11-01&to=2026-11-30")
    assert listing.status_code == 200
    assert [b["brand"] for b in listing.json()["brands"]] == ["ridhi"] and "salesOn" in listing.json()["brands"][0]
    draft = c.post("/api/articles", json={"brand_id": "ridhi", "title": "Scorecard route draft"}, headers=H).json()
    try:
        r = c.get(f"/api/articles/{draft['id']}/scorecard")
        assert r.status_code == 404 and "not published" in r.json()["error"]
    finally:
        run("DELETE FROM article_revisions WHERE article_id = ?", draft["id"])
        run("DELETE FROM articles WHERE id = ?", draft["id"])
    assert remote_client(app).get("/api/analytics/scorecards").status_code == 403

"""Calendar blogs that publish themselves (owner, 9 Dec 2026, switch SEO_AUTO_PUBLISH): a blog the automatic pipeline
wrote and checked goes to Shopify with no person authorizing it, hidden until 10:00 on its day, or live at once if that
time has passed. A blog with open checks, or with the switch off, still waits for a reviewer. No network: Shopify is a fake."""
import json
from datetime import date, datetime, timedelta

import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, get, now, run
from flowmerce.modules.seo.integrations import shopify
from flowmerce.modules.seo.services import ai_budget, auto_blog, calendar_plan, publishing
from tests.unit.seo.test_publish_schedule import FakeShopify

PASSED = {"score": 100, "failures": [], "groups": {}}
ONE_OPEN = {"score": 90, "failures": [{"id": "faq", "ok": False, "label": "FAQ"}], "groups": {}}


@pytest.fixture
def store(users, monkeypatch):
    for table in ("content_schedule", "auto_blogs"):
        run(f"DELETE FROM {table}")
    f = FakeShopify()
    monkeypatch.setattr(config, "allow_live_publish", True)
    monkeypatch.setattr(config, "seo_auto_publish", True)
    monkeypatch.setattr(shopify, "configured", lambda b: True)
    monkeypatch.setattr(shopify, "_gql", f.gql)
    monkeypatch.setattr(shopify, "find_blog", lambda b: {"id": "gid://shopify/Blog/1", "handle": "news"})
    monkeypatch.setattr(shopify, "list_articles", lambda b, blog_id: shopify.Listing(f.listed))
    yield f
    for r in all_rows("SELECT id FROM articles WHERE title LIKE 'AUTOPUB %'"):
        for t in ("publish_requests", "article_revisions", "review_notes", "content_schedule"):
            run(f"DELETE FROM {t} WHERE article_id = ?", r["id"])
        run("DELETE FROM auto_blogs WHERE article_id = ?", r["id"])
        run("DELETE FROM articles WHERE id = ?", r["id"])


def _day(days_ahead):
    return (date.fromisoformat(ai_budget.today()) + timedelta(days=days_ahead)).isoformat()


def _written_blog(handle, days_ahead=3):
    """A draft the automatic pipeline has just written for its calendar slot. Returns (run row, article id, slot id)."""
    aid = run("""INSERT INTO articles (brand_id, title, handle, primary_keyword, body_html, meta_description, author, status, version, content_hash, created_at, updated_at)
                 VALUES ('ridhi', ?, ?, ?, '<p>Body</p>', 'Meta', 'Renu', 'draft', 1, ?, ?, ?)""",
              f"AUTOPUB {handle}", handle, handle, f"hash-{handle}", now(), now()).last_id
    sid = run("INSERT INTO auto_blogs (brand_id, publish_on, status, message, created_at, updated_at) VALUES ('ridhi', ?, 'writing', '', ?, ?)",
              _day(days_ahead), now(), now()).last_id
    admin = get("SELECT id FROM users WHERE role = 'admin' AND active = 1 ORDER BY id LIMIT 1")
    return {"id": 0, "slot_id": sid, "created_by": admin["id"], "brand_id": "ridhi"}, aid, sid


def _finish_with(monkeypatch, checks, handle, days_ahead=3):
    monkeypatch.setattr(auto_blog, "check_article", lambda aid: checks)
    r, aid, sid = _written_blog(handle, days_ahead)
    auto_blog.finish(r, aid)
    return aid, sid


def _moment(iso):
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def _request(aid):
    return get("SELECT * FROM publish_requests WHERE article_id = ? ORDER BY id DESC LIMIT 1", aid)


def test_a_checked_calendar_blog_is_sent_to_shopify_at_once_hidden_until_10_on_its_day(store, monkeypatch):
    aid, sid = _finish_with(monkeypatch, PASSED, "autopub-hidden")

    sent = store.calls[-1]["article"]
    assert sent["isPublished"] is False and _moment(sent["publishDate"]) == _moment(calendar_plan._publish_at(_day(3)))
    assert get("SELECT status FROM articles WHERE id = ?", aid)["status"] == "scheduled"
    req = _request(aid)
    assert req["status"] == "executed" and req["decided_by"] is None and req["decision_note"] == publishing.AUTO_NOTE
    assert get("SELECT 1 FROM audit_log WHERE action = 'publish.authorize_auto' AND entity_id = ?", str(req["id"])) is not None
    assert "Sent to Shopify by Flowmerce" in get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"]
    assert get("SELECT status FROM content_schedule WHERE article_id = ?", aid)["status"] == "done"


def test_with_the_switch_off_the_blog_waits_for_a_reviewer(store, monkeypatch):
    monkeypatch.setattr(config, "seo_auto_publish", False)
    aid, sid = _finish_with(monkeypatch, PASSED, "autopub-off")

    assert store.calls == [] and _request(aid) is None
    assert get("SELECT status FROM articles WHERE id = ?", aid)["status"] == "approved"
    assert "waits for a reviewer" in get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"]
    assert auto_blog.publishes_itself(aid) is False


def test_a_blog_with_an_open_check_waits_for_a_reviewer_even_with_the_switch_on(store, monkeypatch):
    aid, sid = _finish_with(monkeypatch, ONE_OPEN, "autopub-open")

    assert store.calls == [] and auto_blog.publishes_itself(aid) is False
    assert "waits for a reviewer" in get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"]


def test_a_blog_a_person_wrote_never_publishes_itself(store, monkeypatch):
    r, aid, sid = _written_blog("autopub-person")
    run("DELETE FROM auto_blogs WHERE id = ?", sid)                              # not on an automatic calendar slot
    assert auto_blog.publishes_itself(aid) is False


def _entry_for_yesterday(aid):
    admin = get("SELECT id FROM users WHERE role = 'admin' AND active = 1 ORDER BY id LIMIT 1")
    eid = run("""INSERT INTO content_schedule (brand_id, action, run_on, article_id, status, message, created_by, created_at, updated_at)
                 VALUES ('ridhi', 'publish', ?, ?, 'planned', '', ?, ?, ?)""", _day(-1), aid, admin["id"], now(), now()).last_id
    return get("SELECT * FROM content_schedule WHERE id = ?", eid)


def test_a_self_publishing_blog_that_missed_its_10_oclock_goes_live_at_once(store, monkeypatch):
    monkeypatch.setattr(config, "seo_auto_publish", False)                     # finish without sending ...
    aid, sid = _finish_with(monkeypatch, PASSED, "autopub-late")
    monkeypatch.setattr(config, "seo_auto_publish", True)                      # ... then its day passes before it is sent
    run("DELETE FROM content_schedule WHERE article_id = ?", aid)

    assert calendar_plan.run_publish_entry(_entry_for_yesterday(aid)) == 1
    assert store.calls[-1]["article"]["isPublished"] is True
    assert get("SELECT status, shopify_published FROM articles WHERE id = ?", aid) == {"status": "published", "shopify_published": 1}
    assert get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"] == "Published on Shopify by Flowmerce."


def test_a_blog_that_does_not_publish_itself_and_missed_its_day_still_fails_as_before(store, monkeypatch):
    monkeypatch.setattr(config, "seo_auto_publish", False)
    aid, _ = _finish_with(monkeypatch, PASSED, "autopub-late-off")
    run("DELETE FROM content_schedule WHERE article_id = ?", aid)
    entry = _entry_for_yesterday(aid)

    assert calendar_plan.run_publish_entry(entry) == 0
    assert store.calls == [] and get("SELECT status FROM content_schedule WHERE id = ?", entry["id"])["status"] == "failed"


def test_with_live_publishing_off_on_the_server_nothing_is_sent_and_it_waits_for_a_person(store, monkeypatch):
    monkeypatch.setattr(config, "allow_live_publish", False)
    aid, sid = _finish_with(monkeypatch, PASSED, "autopub-server-off")

    assert store.calls == [] and _request(aid)["status"] == "pending"
    msg = get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"]
    assert "ALLOW_LIVE_PUBLISH" in msg and "waits under Publishing" in msg


def test_when_shopify_refuses_the_request_is_marked_failed_and_the_slot_says_so(store, monkeypatch):
    def refuse(b, query, variables=None):
        raise RuntimeError("Shopify is down")
    monkeypatch.setattr(shopify, "_gql", refuse)
    aid, sid = _finish_with(monkeypatch, PASSED, "autopub-refused")

    assert _request(aid)["status"] == "failed"
    assert get("SELECT status FROM articles WHERE id = ?", aid)["status"] == "failed"
    assert "could not send it to Shopify" in get("SELECT message FROM auto_blogs WHERE id = ?", sid)["message"]


def test_the_rule_reads_the_final_check_saved_on_the_slot(store):
    r, aid, sid = _written_blog("autopub-rule")
    run("UPDATE auto_blogs SET status = 'ready', article_id = ?, checks_json = ? WHERE id = ?", aid, json.dumps(PASSED), sid)
    assert auto_blog.publishes_itself(aid) is True
    run("UPDATE auto_blogs SET checks_json = '{}' WHERE id = ?", sid)            # never checked: not sent
    assert auto_blog.publishes_itself(aid) is False

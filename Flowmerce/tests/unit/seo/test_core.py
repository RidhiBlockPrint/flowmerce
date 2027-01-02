from datetime import datetime, timedelta, timezone

import pytest

from flowmerce.modules.seo.auth import hash_password, verify_password
from flowmerce.modules.seo.db import get, now, run
from flowmerce.modules.seo.integrations.shopify_public import parse_atom
from flowmerce.modules.seo.permissions import can
from flowmerce.modules.seo.services import articles, publishing
from flowmerce.modules.seo.services.analytics import gsc_report
from flowmerce.modules.seo.services.demo import clear_demo, load_demo
from flowmerce.modules.seo.services.excel import build_workbook, commit_import, parse_workbook
from flowmerce.modules.seo.util import HttpError, norm_keyword, sanitize_html, similarity


def test_sanitizer_strips_script_and_keeps_markup():
    out = sanitize_html('<h2 onclick="x()">Hi</h2><script>alert(1)</script><p>Text <a href="javascript:alert(1)">bad</a> '
                        '<a href="/products/a" target="_blank">ok</a></p><iframe src="x"></iframe><img src="https://cdn/x.jpg" onerror="y()" alt="A">')
    for bad in ("script", "onclick", "onerror", "javascript:", "iframe"):
        assert bad not in out
    assert "<h2>Hi</h2>" in out
    assert '<a href="/products/a" target="_blank" rel="noopener">ok</a>' in out
    assert '<img src="https://cdn/x.jpg" alt="A" />' in out


def test_keyword_normalisation_and_overlap():
    assert norm_keyword("  Block-Print   Tablecloth!") == "block print tablecloth"
    assert similarity("How to wash block print tablecloths", "Washing block print tablecloths guide") > 0.3
    assert similarity("Christmas tablescape ideas", "Bedding care") == 0


def test_role_permissions():
    assert can("admin", "publish:authorize") and can("reviewer", "publish:authorize")
    assert not can("reviewer", "article:write")
    # SEO & Blog at Full approves and publishes (owner, 31 Dec 2026); Settings and the Claude budget stay with admins.
    assert all(can("seo_manager", p) for p in ("publish:request", "article:review", "publish:authorize"))
    assert not any(can("seo_manager", p) for p in ("users:manage", "integrations:manage", "shipping:mcf_send"))
    assert not any(can("viewer", p) for p in ("article:review", "publish:authorize"))


def test_password_hashing():
    h = hash_password("a very long password")
    assert verify_password("a very long password", h)
    assert not verify_password("wrong password here", h)


def test_article_lifecycle(users):
    m, r = users["seo_manager"], users["reviewer"]
    a = articles.create_article(m, "ridhi", {"title": "Caring for block print linen", "primary_keyword": "block print care"}, "app", "idea")
    assert a["status"] == "idea" and a["version"] == 1
    with pytest.raises(HttpError, match="body"):
        articles.submit_for_review(m, a["id"])
    v2 = articles.save_article(m, a["id"], {"body_html": "<p>Wash cold.</p><script>x</script>", "meta_description": "How to care for block print linen."})
    assert v2["version"] == 2 and v2["status"] == "draft" and "script" not in v2["body_html"]
    assert len(articles.list_revisions(a["id"])) == 2
    with pytest.raises(HttpError, match="version 2"):
        articles.save_article(m, a["id"], {"title": "x", "expected_version": 1})
    articles.submit_for_review(m, a["id"])
    with pytest.raises(HttpError, match="changed"):
        articles.review_article(r, a["id"], "approve", 1, "")
    with pytest.raises(HttpError, match="Say what"):
        articles.review_article(r, a["id"], "request_changes", 2, "")
    ok = articles.review_article(r, a["id"], "approve", 2, "Looks good")
    assert ok["status"] == "approved" and ok["approved_hash"] == ok["content_hash"]
    req = publishing.request_publish(m, a["id"], "publish_now", None, "")
    assert req["status"] == "pending"
    edited = articles.save_article(m, a["id"], {"title": "Caring for hand block print linen"})
    assert edited["status"] == "draft" and edited["approved_hash"] != edited["content_hash"]
    assert get("SELECT status FROM publish_requests WHERE id = ?", req["id"])["status"] == "cancelled"
    with pytest.raises(HttpError, match="Only approved content"):
        publishing.request_publish(m, a["id"], "publish_now", None, "")


def test_a_draft_started_by_mistake_goes_back_to_topics(users):
    m, r = users["seo_manager"], users["reviewer"]
    tid = run("""INSERT INTO topics (brand_id, title, primary_keyword, keyword_norm, status, source, created_by, created_at, updated_at, source_updated_at)
                 VALUES ('ridhi', 'Napkin folds', 'napkin folds', 'napkin folds', 'in_production', 'manual', ?, ?, ?, ?)""", m["id"], now(), now(), now()).last_id
    a = articles.create_article(m, "ridhi", {"title": "Napkin folds", "primary_keyword": "napkin folds", "topic_id": tid}, "app", "idea")
    assert articles.back_to_topic(m, a["id"])["topicId"] == tid
    assert get("SELECT 1 FROM articles WHERE id = ?", a["id"]) is None
    assert get("SELECT COUNT(*) n FROM article_revisions WHERE article_id = ?", a["id"])["n"] == 0
    assert get("SELECT status FROM topics WHERE id = ?", tid)["status"] == "approved"
    assert get("SELECT 1 FROM audit_log WHERE action = 'article.back_to_topic'") is not None

    # Once approved, or not from a topic, it stays.
    b = articles.create_article(m, "ridhi", {"title": "Napkin folds", "primary_keyword": "napkin folds", "topic_id": tid,
                                             "body_html": "<p>Fold.</p>", "meta_description": "Folds."}, "app", "draft")
    articles.submit_for_review(m, b["id"])
    articles.review_article(r, b["id"], "approve", b["version"], "")
    with pytest.raises(HttpError, match="not been approved"):
        articles.back_to_topic(m, b["id"])
    c = articles.create_article(m, "ridhi", {"title": "Loose idea"}, "app", "idea")
    with pytest.raises(HttpError, match="not started from a topic"):
        articles.back_to_topic(m, c["id"])


def test_publishing_guardrails(users):
    m, r = users["seo_manager"], users["reviewer"]
    a = articles.create_article(m, "cpc", {"title": "Formal table settings", "primary_keyword": "formal table setting", "body_html": "<p>Body</p>", "meta_description": "Meta"})
    articles.submit_for_review(m, a["id"])
    articles.review_article(r, a["id"], "approve", a["version"], "")
    req = publishing.request_publish(m, a["id"], "publish_now", None, "please")
    with pytest.raises(HttpError, match="Type PUBLISH"):
        publishing.authorize_request(r, req["id"], "publish", "")
    with pytest.raises(HttpError) as e:  # their own request: only ALLOW_LIVE_PUBLISH stops it, before any Shopify call
        publishing.authorize_request(m, req["id"], "PUBLISH", "")
    assert e.value.status == 423
    assert get("SELECT status FROM publish_requests WHERE id = ?", req["id"])["status"] == "pending"
    assert get("SELECT shopify_published FROM articles WHERE id = ?", a["id"])["shopify_published"] == 0
    publishing.reject_request(r, req["id"], "Not this week")
    assert get("SELECT status FROM articles WHERE id = ?", a["id"])["status"] == "approved"
    soon = (datetime.now(timezone.utc) + timedelta(minutes=1)).isoformat()
    with pytest.raises(HttpError, match="10 minutes"):
        publishing.request_publish(m, a["id"], "schedule", soon, "")


def test_drafts_have_no_way_to_shopify(users):
    """Owner decision 2026-11-24: drafts stay in Flowmerce. Only an authorized publish request writes to Shopify."""
    from flowmerce.modules.seo.integrations import shopify
    from flowmerce.modules.seo.permissions import PERMISSIONS
    from flowmerce.modules.seo.services import workflow
    assert not hasattr(publishing, "save_shopify_draft") and not hasattr(shopify, "create_hidden_draft")
    assert "shopify:draft" not in PERMISSIONS
    assert "shopify_draft" not in {s["key"] for s in workflow.STAGES}


def test_public_atom_feed_parsing():
    xml = """<feed><entry><id>x</id><published>2026-06-10T05:26:34-07:00</published><updated>2026-06-10T05:55:58-07:00</updated>
      <link rel="alternate" type="text/html" href="https://cottonprintclub.com/blogs/blogs/formal-table"/><title>Can I &amp; should I?</title>
      <author><name>Cotton Print Club</name></author><category term="Tablecloths"/>
      <summary type="html"><![CDATA[<p>Yes.</p><p><a class="read-more" href="x">More</a></p>]]></summary><content type="html">&lt;p&gt;Body&lt;/p&gt;</content></entry></feed>"""
    [e] = parse_atom(xml)
    assert e["handle"] == "formal-table" and e["title"] == "Can I & should I?" and e["author"] == "Cotton Print Club"
    assert e["body_html"] == "<p>Body</p>" and e["summary_html"] == "<p>Yes.</p>" and e["tags"] == ["Tablecloths"]


def test_excel_round_trip_validation_and_duplicates(users):
    today = datetime.now()
    buf = build_workbook("keywords", [
        {"brand": "ridhi", "keyword": "block print tablecloth", "search_volume": 1900, "keyword_difficulty": 22, "source_tool": "Semrush", "source_date": today},
        {"brand": "ridhi", "keyword": "Block-Print Tablecloth", "search_volume": 1900, "source_tool": "Semrush", "source_date": today},
        {"brand": "nope", "keyword": "x", "search_volume": -5, "source_tool": "Semrush", "source_date": today},
    ], {})
    p = parse_workbook("keywords", buf)
    assert (p["summary"]["total"], p["summary"]["valid"], p["summary"]["duplicatesInFile"]) == (3, 2, 1)
    bad = next(r for r in p["rows"] if r["errors"])
    assert any("brand" in e for e in bad["errors"]) and any("search_volume" in e for e in bad["errors"])
    res = commit_import(users["seo_manager"], "keywords", buf, "kw.xlsx", "skip")
    assert (res["inserted"], res["duplicates"], res["rejected"]) == (1, 1, 1)
    assert parse_workbook("keywords", buf)["summary"]["duplicatesExisting"] == 1
    with pytest.raises(HttpError, match="keywords"):
        parse_workbook("gsc_pages", buf)


# The tests share one database: a Search Console row left behind showed as Search clicks
# in the Home tests that ran later (found 16 Dec 2026), so these tests remove their rows.
IMPORTED_PAGE = "/blogs/blogs/formal-table"


def _remove_imported_search_rows():
    run(
        "DELETE FROM gsc_page_daily WHERE brand_id = 'cpc' AND source = 'excel' AND page = ?",
        IMPORTED_PAGE,
    )


@pytest.fixture
def imported_search_rows_removed(users):
    """The Search Console rows a test imports from Excel, removed when it ends."""
    yield
    _remove_imported_search_rows()


@pytest.fixture
def cpc_imported_search_row(users):
    """One Cotton Print Club Search Console row imported from Excel, dated 5 days ago (the day it
    gives), removed when the test ends."""
    day = (datetime.now() - timedelta(days=5)).strftime("%Y-%m-%d")
    run(
        """INSERT INTO gsc_page_daily
           (brand_id, date, page, clicks, impressions, ctr, position, source, imported_at)
           VALUES (?,?,?,?,?,?,?,?,?)""",
        "cpc", day, IMPORTED_PAGE, 12, 300, 0.04, 7.2, "excel", now(),
    )
    yield day
    _remove_imported_search_rows()


def test_excel_gsc_import_feeds_analytics(users, imported_search_rows_removed):
    d = datetime.now() - timedelta(days=5)
    buf = build_workbook("gsc_pages", [
        {"brand": "cpc", "date": d, "page": "https://cottonprintclub.com/blogs/blogs/formal-table", "clicks": 12, "impressions": 300, "position": 7.2, "source_timestamp": datetime.now()},
        {"brand": "cpc", "date": d, "page": "/blogs/blogs/other", "clicks": 50, "impressions": 10, "position": 3, "source_timestamp": datetime.now()},
    ], {})
    r = commit_import(users["seo_manager"], "gsc_pages", buf, "gsc.xlsx", "skip")
    assert (r["inserted"], r["rejected"]) == (1, 1)
    day = d.strftime("%Y-%m-%d")
    rep = gsc_report("cpc", day, day)
    assert rep["source"]["kind"] == "excel" and rep["totals"]["clicks"] == 12


def test_demo_data_only_in_explicit_demo_mode(users, monkeypatch, cpc_imported_search_row):
    from flowmerce.modules.seo.config import config
    from flowmerce.modules.seo.util import HttpError
    day = cpc_imported_search_row
    with pytest.raises(HttpError) as e:           # normal mode: loading demo data is refused
        load_demo(users["admin"])
    assert e.value.code == "demo_mode_off"

    monkeypatch.setattr(config, "demo_mode", True)
    load_demo(users["admin"])
    assert gsc_report("cpc", day, day)["source"]["kind"] == "demo"     # demo mode: demo only, even where real rows exist
    assert gsc_report("ridhi", day, day)["source"]["kind"] == "demo"

    monkeypatch.setattr(config, "demo_mode", False)
    assert gsc_report("cpc", day, day)["source"]["kind"] == "excel"    # normal mode: real data only
    assert gsc_report("ridhi", day, day)["source"]["kind"] is None     # no real data: missing, never demo
    clear_demo(users["admin"])

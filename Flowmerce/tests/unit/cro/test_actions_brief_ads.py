"""CRO 2026-11-30: owners and due dates, the morning brief, and Ads x landing pages. No network."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pytest

from flowmerce.modules.cro import ads_landing, brief, brief_mail, service
from flowmerce.modules.shipping.supabase import SupabaseError


# ----------------------------------------------------------------------------- owners
def test_owner_and_due_date_are_checked_and_saved(monkeypatch: pytest.MonkeyPatch) -> None:
    from zoneinfo import ZoneInfo

    monkeypatch.setattr(service, "store_timezone", lambda _s: ZoneInfo("UTC"))
    saved: list[tuple[Any, ...]] = []
    monkeypatch.setattr(service.data, "set_rec_owner", lambda *a: saved.append(a))
    out = service.set_rec_owner(
        "ridhi", {"key": "landing_fix:/", "owner": " Design team ", "due_date": "2026-12-05"}, "me"
    )
    assert out == {"key": "landing_fix:/", "owner": "Design team", "due_date": "2026-12-05"}
    assert saved == [("RBP", "landing_fix:/", "Design team", "2026-12-05", "me")]
    cleared = service.set_rec_owner("ridhi", {"key": "k", "owner": "", "due_date": ""}, "me")
    assert cleared["owner"] is None and cleared["due_date"] is None
    with pytest.raises(service.InputError):
        service.set_rec_owner("ridhi", {"key": "k", "due_date": "5 Dec"}, "me")
    with pytest.raises(service.InputError):
        service.set_rec_owner("ridhi", {"key": "k", "owner": "x" * 201}, "me")
    with pytest.raises(service.InputError):
        service.set_rec_owner("ridhi", {"key": ""}, "me")


def test_overdue_only_for_open_work_past_its_day() -> None:
    today = date(2026, 11, 30)
    assert service.overdue({"status": "open", "due_date": "2026-11-29"}, today)
    assert service.overdue({"status": "in_progress", "due_date": "2026-11-01"}, today)
    assert not service.overdue({"status": "open", "due_date": "2026-11-30"}, today)
    assert not service.overdue({"status": "done", "due_date": "2026-11-01"}, today)
    assert not service.overdue({"status": "open", "due_date": None}, today)


class _Client:
    """A Supabase client whose owner columns do not exist yet (122 not run)."""

    def __init__(self) -> None:
        self.selects: list[str] = []

    def select(self, table: str, params: list[tuple[str, str]], **_: Any) -> Any:
        cols = dict(params)["select"]
        self.selects.append(cols)
        if "owner" in cols:
            raise SupabaseError("query_error", "column does not exist", 400, "42703")
        return type("P", (), {"rows": [{"rec_key": "a", "status": "done"}]})()

    def upsert(self, *_: Any, **__: Any) -> None:
        raise SupabaseError("query_error", "column not found", 400, "PGRST204")


def test_statuses_still_read_before_122_is_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service.data, "owner_columns_missing", False)
    c = _Client()
    assert service.data.rec_statuses("RBP", c)["a"]["status"] == "done"  # type: ignore[arg-type]
    assert service.data.owner_columns_missing
    with pytest.raises(SupabaseError) as e:
        service.data.set_rec_owner("RBP", "a", "Ads", None, "me", c)  # type: ignore[arg-type]
    assert e.value.state == "schema_missing" and "122_cro_action_owner.sql" in e.value.message


# ----------------------------------------------------------------------------- ads x landing
ADS = [
    {"name": "Quilt video", "spend": 300.0, "lpv": 1500, "purchases": 4, "value": 400.0,
     "link_url": "https://shop.com/collections/quilts?utm_source=fb"},
    {"name": "Quilt carousel", "spend": 100.0, "lpv": 500, "purchases": 1, "value": 90.0,
     "link_url": "https://shop.com/collections/quilts/"},
    {"name": "Napkins", "spend": 200.0, "lpv": 800, "purchases": 9, "value": 700.0,
     "link_url": "https://shop.com/products/napkins"},
    {"name": "Tiny", "spend": 20.0, "lpv": 40, "purchases": 0, "value": 0.0,
     "link_url": "https://shop.com/pages/about"},
]  # fmt: skip
PAGES = [
    {"path": "/collections/quilts", "sessions": 4000, "conversion_rate": 0.8, "bounce_rate": 61.0,
     "added_to_cart_rate": 3.0, "revenue_per_session": 0.9},
    {"path": "/products/napkins", "sessions": 2000, "conversion_rate": 3.5, "bounce_rate": 35.0,
     "added_to_cart_rate": 9.0, "revenue_per_session": 3.4},
]  # fmt: skip


def test_ads_are_joined_with_the_page_they_pay_for() -> None:
    rows = {r["path"]: r for r in ads_landing.join(ADS, PAGES, store_cvr=2.0, aov=100.0)}
    q = rows["/collections/quilts"]
    assert q["spend"] == 400.0 and q["ad_visits"] == 2000 and q["ad_count"] == 2
    assert q["verdict"] == "fix_page"
    assert q["impact"] == pytest.approx(2000 * 1.2 / 100 * 100)  # visits x gap x AOV
    assert q["cost_per_ad_visit"] == 0.2 and q["left_per_ad_visit"] == pytest.approx(0.7)
    assert q["better_page"] == "/products/napkins"
    assert rows["/products/napkins"]["verdict"] == "scale"
    assert rows["/pages/about"]["verdict"] == "no_page_data"  # Shopify has no row for it
    assert list(rows) == ["/collections/quilts", "/products/napkins", "/pages/about"]  # by spend


def test_ads_x_landing_recommendations() -> None:
    recs = ads_landing.items(ads_landing.join(ADS, PAGES, 2.0, 100.0), 2.0)
    by = {r["key"]: r for r in recs}
    fix = by["ads_page_fix:/collections/quilts"]
    assert fix["action"] == "fix" and fix["page_path"] == "/collections/quilts"
    assert any("/products/napkins" in s for s in fix["steps"])
    assert by["ads_page_scale:/products/napkins"]["action"] == "promote"
    assert all(r["measure"] and r["diagnosis"] and r["evidence_list"] for r in recs)


def test_small_spend_is_never_flagged() -> None:
    small = [{**a, "spend": 10.0} for a in ADS[:1]]
    assert ads_landing.join(small, PAGES, 2.0, 100.0)[0]["verdict"] == "ok"


# ----------------------------------------------------------------------------- brief
def _day(d: str, reached: int, done: int) -> dict[str, Any]:
    return {
        "date": d,
        "reached_checkout": reached,
        "checkout_completion_rate": round(done / reached * 100, 1) if reached else None,
    }


def test_checkout_check_flags_a_sudden_drop() -> None:
    today = date(2026, 11, 30)  # yesterday: Sunday 29 Nov
    past = [_day(d, 100, 50) for d in ("2026-11-22", "2026-11-15", "2026-11-08", "2026-11-01")]
    bad = brief.checkout_check([*past, _day("2026-11-29", 100, 30)], today)
    assert bad["average"] == 50.0 and bad["rate"] == 30.0 and bad["drop_percent"] == 40.0
    assert bad["flag"]
    ok = brief.checkout_check([*past, _day("2026-11-29", 100, 45)], today)
    assert not ok["flag"]
    few = brief.checkout_check([*past, _day("2026-11-29", 10, 1)], today)
    assert not few["flag"]  # too few checkouts to judge


def test_brief_text_has_every_part() -> None:
    today = date(2026, 11, 30)
    out = brief.compose(
        store_name="Ridhi Block Print",
        today=today,
        cvr={"yesterday_cvr": 1.8, "baseline_cvr": 2.2, "drop_percent": 18.2,
             "yesterday_sessions": 2800},
        sales={"orders": 50, "gross": 5200.0, "discounts": 200.0},
        checkout={"flag": True, "rate": 30.0, "average": 50.0, "reached": 100},
        alerts=[{"message": "Conversion fell", "resolved_at": None},
                {"message": "Old", "resolved_at": "x"}],
        actions=[
            {"key": "a", "title": "Fix quilts page", "impact": 2400.0, "owner": "Design team",
             "status": "open", "due_date": "2026-11-28", "overdue": True},
            {"key": "b", "title": "Grow email", "impact": 900.0, "owner": None,
             "status": "in_progress", "due_date": None, "overdue": False},
            {"key": "c", "title": "Done one", "impact": 5.0, "status": "done"},
            {"key": "p", "title": "One quilt page", "impact": 9.0, "status": "open",
             "part_of": "a", "owner": "Ads", "due_date": "2026-11-27", "overdue": True},
            {"key": "i", "title": "An idea", "impact": None, "status": "open", "kind": "playbook"},
        ],
        fixes=[{"name": "Fix: Sticky cart", "end_date": "2026-11-27",
                "result": {"state": "finished", "verdict": "win", "change": 0.4,
                           "change_unit": "pts"}}],
        app_url="https://app.example/cro?tab=recommendations",
    )  # fmt: skip
    t = out["text"]
    assert t.startswith("*Ridhi Block Print · CRO brief · Mon 30 Nov*")
    assert "2,800 visits" in t and "1.80% (usual Sunday: 2.20%)" in t and "$5,000 sales" in t
    assert "Checkout completion fell to 30%" in t and "Conversion fell" in t and "Old" not in t
    assert "2 actions are overdue" in t and "Design team" in t and "One quilt page (Ads" in t
    assert "3. " not in t and "An idea" not in t  # an idea or a part of "a" is not for today
    assert "1. Fix quilts page · ≈ $2,400 · Design team" in t and "Done one" not in t
    assert "2. Grow email · ≈ $900 · no owner yet" in t
    assert "Sticky cart: worked (+0.4 pts)" in t
    assert out["subject"].endswith("needs a look")
    assert [a["key"] for a in out["do_today"]] == ["a", "b"]


def test_brief_is_due_once_a_day_after_the_hour() -> None:
    at = datetime(2026, 11, 30, 8, 5)
    assert brief_mail.is_due(at, 8, None)
    assert brief_mail.is_due(at, 8, "2026-11-29")
    assert not brief_mail.is_due(at, 8, "2026-11-30")
    assert not brief_mail.is_due(datetime(2026, 11, 30, 7, 59), 8, None)


def test_brief_mail_is_off_until_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    for k in ("CRO_BRIEF_EMAIL_TO", "SMTP_HOST", "SMTP_USER", "SMTP_FROM"):
        monkeypatch.delenv(k, raising=False)
    assert brief_mail.send_due("ridhi", datetime(2026, 11, 30, 9)) == "off"
    monkeypatch.setenv("CRO_BRIEF_EMAIL_TO", "a@example.com, not-an-email")
    monkeypatch.setenv("SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_USER", "bot@example.com")
    cfg = brief_mail.mail_config()
    assert cfg.ready and cfg.to == ("a@example.com",) and cfg.sender == "bot@example.com"


def test_ads_figures_join_an_existing_landing_fix_instead_of_counting_twice() -> None:
    page_fix = {
        "key": "landing_fix:/collections/quilts",
        "kind": "landing_fix",
        "segment": "Collection · /collections/quilts",
        "evidence_list": ["page line"],
        "steps": ["page step"],
        "impact": 1000.0,
    }
    ad_items = ads_landing.items(ads_landing.join(ADS, PAGES, 2.0, 100.0), 2.0)
    merged = ads_landing.merge([page_fix], ad_items)
    keys = [r["key"] for r in merged]
    assert "ads_page_fix:/collections/quilts" not in keys  # joined the page's own item
    assert "ads_page_scale:/products/napkins" in keys
    q = merged[0]
    assert q["impact"] == 1000.0 and q["segment"].endswith("paid by Meta ads")
    assert any("Meta spend" in e for e in q["evidence_list"])
    assert any("/products/napkins" in s for s in q["steps"])


# ----------------------------------------------------------------------------- D2C playbook
def test_playbook_items_are_actions_that_never_touch_the_store() -> None:
    from flowmerce.modules.cro import playbook

    items = playbook.items(aov=100.0, cvr=2.2, values=[80.0, 120.0, 140.0, 60.0])
    keys = [i["key"] for i in items]
    assert len(items) == 7 and len(set(keys)) == 7 and all(k.startswith("playbook:") for k in keys)
    for i in items:
        assert i["kind"] == "playbook" and i["action"] == "test" and i["impact"] is None
        assert i["steps"] and i["where"] and i["seen_at"] and i["measure"]["check_after_days"] == 21
        assert i["experiment_metric"] in ("conversion_rate", "aov")
    gift = next(i for i in items if i["key"] == "playbook:gift_threshold")
    assert gift["title"] == "Free gift for orders over $130"  # 100 x 1.3, rounded up to $10
    assert "25% of orders already reach $130" in gift["diagnosis"]  # only 140
    assert gift["experiment_metric"] == "aov"


def test_gift_threshold() -> None:
    from flowmerce.modules.cro import playbook

    assert playbook.gift_threshold(None, [1.0]) is None
    empty = {"amount": 120.0, "share_above": None, "orders": 0}
    assert playbook.gift_threshold(87.0, None) == empty
    without = playbook.items(aov=None, cvr=None)
    assert all("None" not in i["title"] + i["diagnosis"] for i in without)


def test_blog_posts_are_judged_against_a_quarter_of_the_store_rate() -> None:
    from flowmerce.modules.cro import recommendations

    landing = {
        "pages": [
            {"path": "/blogs/news/how-to-choose-the-right-tablecloth-size-a-complete-guide",
             "page_type": "Article", "sessions": 3000, "conversion_rate": 0.0,
             "bounce_rate": 80.0, "added_to_cart_rate": 0.5},
            {"path": "/blogs/news/quilt-care", "page_type": "Article", "sessions": 3000,
             "conversion_rate": 0.7, "bounce_rate": 70.0, "added_to_cart_rate": 1.0},
        ],
        "by_device": [{"sessions": 10000, "conversion_rate": 2.4, "bounce_rate": 45.0,
                       "added_to_cart_rate": 6.0}],
    }  # fmt: skip
    items = recommendations._landing_items(landing, 2.4, 100.0, "before")
    assert [i["key"] for i in items] == [
        "landing_fix:/blogs/news/how-to-choose-the-right-tablecloth-size-a-complete-guide"
    ]  # 0.7% is above a quarter of 2.4% (0.6%): that post is fine
    blog = items[0]
    assert blog["title"].startswith("Link the blog post 'How to choose the right tablecloth size")
    assert "…" in blog["title"]
    assert blog["impact"] == pytest.approx(3000 * 0.6 / 100 * 100)  # a quarter of the gap
    assert "quarter of the store rate" in blog["impact_formula"]


# ----------------------------------------------------------------------------- kept recommendations
def test_recommendations_are_built_once_then_kept_until_a_write(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The build reads about 13 sources (up to 21 s hosted, 2 Dec 2026): pages share one answer for
    15 minutes; any CRO write for that store (data.forget_reads) makes the next read build anew."""
    # Team tasks off, whatever the local .env says: this test is about the kept answer, and with the
    # switch on each card also gets its task (11 Dec 2026: CRO_TEAM_TASKS=on locally failed it).
    monkeypatch.delenv("CRO_TEAM_TASKS", raising=False)
    service.data.forget_reads()
    builds: list[str] = []
    monkeypatch.setattr(
        service, "_build_recommendations", lambda b: builds.append(b) or {"recommendations": [b]}
    )
    first = service.recommendation_list("ridhi")
    assert service.recommendation_list("ridhi") is first
    assert builds == ["ridhi"]
    service.recommendation_list("cpc")
    assert builds == ["ridhi", "cpc"]  # each store keeps its own
    service.data.forget_reads("RBP")  # e.g. a status change for Ridhi
    service.recommendation_list("ridhi")
    service.recommendation_list("cpc")
    assert builds == ["ridhi", "cpc", "ridhi"]
    service.data.forget_reads()


def test_page_answers_are_kept_per_store_and_range_until_a_write() -> None:
    """CRO page answers (service._kept) are rebuilt in 1-3 s on the hosted server; one answer per
    store and arguments is shared for 5 minutes, and a write for that store forgets it."""
    service.data.forget_reads()
    builds: list[tuple[str, str]] = []

    @service._kept
    def report(brand: str, rq: service.RangeQuery) -> dict[str, Any]:
        builds.append((brand, str(rq.frm)))
        return {"brand": brand}

    week = service.RangeQuery(frm="2026-11-24", to="2026-11-30")
    first = report("ridhi", week)
    assert report("ridhi", week) is first
    report("ridhi", service.RangeQuery(frm="2026-11-01", to="2026-11-30"))
    report("cpc", week)
    assert len(builds) == 3  # another range or store is its own answer
    service.data.forget_reads("RBP")
    report("ridhi", week)
    report("cpc", week)
    assert len(builds) == 4
    service.data.forget_reads()


def test_kept_reads_never_grow_past_their_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    service.data.forget_reads()
    monkeypatch.setattr(service.data, "READS_MAX", 5)
    for i in range(12):
        service.data.recent(("answer", "RBP", str(i)), lambda i=i: i)
    assert len(service.data._reads) == 5
    service.data.forget_reads()


def test_requests_at_the_same_time_share_one_build() -> None:
    """Two builds of the recommendations at once dropped an action from one answer (2 Dec 2026):
    a second request for the same key waits for the first build and gets its answer."""
    import threading
    import time

    service.data.forget_reads()
    loads: list[int] = []

    def slow() -> dict[str, int]:
        loads.append(1)
        time.sleep(0.2)
        return {"n": len(loads)}

    got: list[Any] = []
    threads = [
        threading.Thread(
            target=lambda: got.append(service.data.recent(("answer", "RBP", "x"), slow))
        )
        for _ in range(3)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert loads == [1] and got[0] is got[1] is got[2]
    service.data.forget_reads()

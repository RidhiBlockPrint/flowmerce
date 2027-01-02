"""The /api/creative routes, through the real application.

Proves the router is actually mounted on the app (a module that fails to import is skipped
silently by design, so only a request shows it is really there), and that each route answers in
demo mode without any credential or network call.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.fixtures.seo import local_client

ENV_KEYS = (
    "RIDHI_META_AD_ACCOUNT_ID",
    "RIDHI_META_ACCESS_TOKEN",
    "CPC_META_AD_ACCOUNT_ID",
    "CPC_META_ACCESS_TOKEN",
    "GOOGLE_ADS_DEVELOPER_TOKEN",
    "GOOGLE_ADS_REFRESH_TOKEN",
    "RIDHI_GOOGLE_ADS_CUSTOMER_ID",
    "CPC_GOOGLE_ADS_CUSTOMER_ID",
    "CREATIVE_DEMO",
    "DEMO_MODE",
)


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> Any:
    """The real application with no ad credentials set, so Creative answers in demo mode."""
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    from flowmerce.modules.seo.app import create_app

    return create_app()


def test_creative_insights_route_is_mounted(app: Any) -> None:
    response = local_client(app).get("/api/creative/insights?brand=ridhi")
    assert response.status_code == 200
    body = response.json()
    assert body["source"] == "demo"
    assert body["adsSeen"] == 6
    assert body["comparisons"]["formatRoas"]["best"]["key"] == "video"


def test_creative_insights_and_trend_honour_an_explicit_date_range(app: Any) -> None:
    client = local_client(app)
    insights = client.get("/api/creative/insights?brand=ridhi&from=2026-01-01&to=2026-01-07")
    assert insights.status_code == 200
    assert insights.json()["from"] == "2026-01-01"
    assert insights.json()["to"] == "2026-01-07"

    trend = client.get("/api/creative/trend?brand=ridhi&from=2026-01-01&to=2026-01-07")
    assert trend.status_code == 200
    assert trend.json()["from"] == "2026-01-01"
    assert len(trend.json()["days"]) == 7


def test_winners_answers_only_while_its_switch_is_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.seo.api import pages_off

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    monkeypatch.setenv("CREATIVE_WINNERS", "")
    off = client.get("/api/creative/winners?brand=ridhi")
    assert (off.status_code, off.json()["code"]) == (404, "switched_off")
    assert "creativeWinners" in pages_off()

    monkeypatch.setenv("CREATIVE_WINNERS", "on")
    on = client.get("/api/creative/winners?brand=ridhi&from=2026-01-01&to=2026-01-07")
    assert on.status_code == 200
    body = on.json()
    assert (body["source"], body["from"], body["to"]) == ("demo", "2026-01-01", "2026-01-07")
    assert body["cards"] and body["minPurchases"] == 10
    assert "creativeWinners" not in pages_off()


def test_google_answers_only_while_its_switch_is_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.seo.api import pages_off
    from flowmerce.modules.seo.section_access import section_of

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    monkeypatch.setenv("CREATIVE_GOOGLE", "")
    off = client.get("/api/creative/google?brand=ridhi")
    assert (off.status_code, off.json()["code"]) == (404, "switched_off")
    assert "creativeGoogle" in pages_off()
    client.headers["X-Requested-With"] = "blog-ops"
    press = client.post("/api/creative/google/7/words?brand=ridhi")
    assert (press.status_code, press.json()["code"]) == (404, "switched_off")

    monkeypatch.setenv("CREATIVE_GOOGLE", "on")
    on = client.get("/api/creative/google?brand=ridhi")
    assert on.status_code == 200 and on.json()["demo"] is True
    assert client.get("/api/creative/google?brand=other").status_code == 400
    assert "creativeGoogle" not in pages_off()
    no_ad = client.post("/api/creative/google/7/words?brand=ridhi")
    assert no_ad.status_code == 400 and "not on the page" in no_ad.json()["error"]
    assert section_of("/api/creative/google") == "creative", "it shows costs"


def test_faded_ads_answer_only_while_both_switches_are_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = local_client(app)
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    ask = "/api/creative/winners/faded?brand=ridhi&from=2026-01-01&to=2026-01-07"
    for winners, faded in (("on", ""), ("", "on")):
        monkeypatch.setenv("CREATIVE_WINNERS", winners)
        monkeypatch.setenv("CREATIVE_FADED", faded)
        off = client.get(ask)
        assert (off.status_code, off.json()["code"]) == (404, "switched_off")
    monkeypatch.setenv("CREATIVE_WINNERS", "on")
    page = "/api/creative/winners?brand=ridhi&from=2026-01-{}&to=2026-01-07"
    assert client.get(page.format("01")).json()["fadedMarks"] is True, "the page asks for them"
    monkeypatch.setenv("CREATIVE_FADED", "")
    assert client.get(page.format("02")).json()["fadedMarks"] is False
    monkeypatch.setenv("CREATIVE_FADED", "on")
    on = client.get(ask)
    assert on.status_code == 200
    assert on.json() == {"brand": "ridhi", "from": "2026-01-01", "to": "2026-01-07", "faded": {}}


def test_the_board_answers_only_while_its_switch_is_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.seo.api import pages_off

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    write = {"X-Requested-With": "blog-ops"}
    card = "/api/creative/board/00000000-0000-4000-8000-000000000001?brand=ridhi"
    monkeypatch.setenv("CREATIVE_TO_MAKE", "")
    assert "creativeToMake" in pages_off()
    for answer in (
        client.get("/api/creative/board?brand=ridhi"),
        client.get("/api/creative/board/suggestions?brand=ridhi"),
        client.get("/api/creative/board/choices?brand=ridhi&ad=11"),
        client.get(card),
        client.post("/api/creative/board?brand=ridhi", json={"source": "concept"}, headers=write),
        client.patch(card, json={"note": "x"}, headers=write),
    ):
        assert (answer.status_code, answer.json()["code"]) == (404, "switched_off")

    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    assert "creativeToMake" not in pages_off()
    page = client.get("/api/creative/board?brand=ridhi")
    assert page.status_code == 200 and page.json()["demo"] is True
    assert client.get("/api/creative/board/suggestions?brand=ridhi").json()["ideas"] == []
    refused = client.post("/api/creative/board?brand=ridhi", json={}, headers=write)
    assert refused.status_code == 412, "nothing is started in the demo"


def test_video_notes_answer_only_while_their_switch_is_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = local_client(app)
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    write = {"X-Requested-With": "blog-ops"}
    calls = (
        lambda: client.get("/api/creative/video?brand=ridhi&ad=11"),
        lambda: client.get("/api/creative/video/files?brand=ridhi&ad=11"),
        lambda: client.get("/api/creative/video/thumb?path=/a.mp4"),
        lambda: client.post("/api/creative/video?brand=ridhi", json={"ad": "11"}, headers=write),
    )
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", "")
    for call in calls:
        assert (call().status_code, call().json()["code"]) == (404, "switched_off")
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", "on")
    assert calls[0]().status_code == 412 and calls[3]().status_code == 412, "not in the demo"
    assert client.get("/api/creative/video/thumb?path=/salary.pdf").status_code == 400


@pytest.mark.parametrize(("level", "status"), [("view", 403), ("full", 200)])
def test_only_full_creative_access_looks_through_dropbox(
    app: Any, monkeypatch: pytest.MonkeyPatch, level: str, status: int
) -> None:
    from flowmerce.modules.creative import api, video_details, video_files

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", "on")
    person = {"access": {"role": "member", "levels": {"creative": level}}}
    monkeypatch.setattr(api, "require_perm", lambda *_: person)
    monkeypatch.setattr(video_files, "picture", lambda _p: b"jpg")
    monkeypatch.setattr(video_details, "files", lambda *_: [])
    monkeypatch.setattr(video_details, "page", lambda _b, _a, may: {"may": may})
    assert client.get("/api/creative/video/thumb?path=/a.mp4").status_code == status
    assert client.get("/api/creative/video/files?ad=1&q=payroll").status_code == status
    assert client.get("/api/creative/video?ad=1").json() == {"may": level == "full"}


@pytest.mark.parametrize(("level", "status"), [("view", 403), ("full", 200)])
def test_only_who_may_change_the_board_searches_footage_and_products(
    app: Any, monkeypatch: pytest.MonkeyPatch, level: str, status: int
) -> None:
    from flowmerce.modules.creative import api, footage, product_facts

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    monkeypatch.setenv("CREATIVE_FOOTAGE", "on")
    person = {"access": {"role": "member", "levels": {"creators": level}}}
    monkeypatch.setattr(api, "require_perm", lambda *_: person)
    monkeypatch.setattr(footage, "search", lambda _q: [])
    monkeypatch.setattr(product_facts, "search", lambda _b, _q: [])
    monkeypatch.setattr(footage, "picture", lambda *a: str(a[3]).encode())
    assert client.get("/api/creative/board/footage?q=hem").status_code == status
    assert client.get("/api/creative/board/products?q=floral").status_code == status
    thumb = client.get("/api/creative/board/c1/thumb?path=/a.jpg")
    assert thumb.text == str(level == "full")
    monkeypatch.setenv("CREATIVE_FOOTAGE", "")
    assert client.get("/api/creative/board/footage?q=hem").status_code == 404
    assert client.get("/api/creative/board/c1/thumb?path=/a.jpg").status_code == 404


def test_customer_words_answer_only_while_their_switch_is_on(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from flowmerce.modules.creative import review_themes, reviews
    from flowmerce.modules.seo.api import pages_off

    client = local_client(app)
    monkeypatch.setenv("CREATIVE_REVIEWS", "")
    head = {"X-Requested-With": "blog-ops"}
    at = "/api/creative/reviews?brand=cpc"
    off = client.get("/api/creative/reviews?brand=ridhi")
    assert (off.status_code, off.json()["code"]) == (404, "switched_off")
    assert client.post(at, json={"sort": "Quilt"}, headers=head).status_code == 404
    assert "creativeReviews" in pages_off()

    monkeypatch.setenv("CREATIVE_REVIEWS", "on")
    asked: list[Any] = []
    monkeypatch.setattr(reviews, "read", lambda b, n: asked.append((b, n)) or {"kept": 2})
    monkeypatch.setattr(review_themes, "sort", lambda b, k, _by: asked.append((b, k)) or {})
    assert client.post(at, json={"read": 4}, headers=head).status_code == 200
    assert client.post(at, json={"sort": "Quilt"}, headers=head).status_code == 200
    assert asked == [("cpc", 4), ("cpc", "Quilt")]
    assert "creativeReviews" not in pages_off()


def test_creative_insights_rejects_a_badly_formed_date(app: Any) -> None:
    response = local_client(app).get(
        "/api/creative/insights?brand=ridhi&from=not-a-date&to=2026-01-07"
    )
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


def test_creative_concepts_and_brief_routes(app: Any) -> None:
    client = local_client(app)
    concepts = client.get("/api/creative/concepts?brand=ridhi")
    assert concepts.status_code == 200
    assert len(concepts.json()["concepts"]) == 3

    brief = client.get("/api/creative/concepts/1/brief?brand=ridhi")
    assert brief.status_code == 200
    assert "From the carved block to your table" in brief.json()["markdown"]


def test_brief_for_an_unknown_concept_is_a_400(app: Any) -> None:
    response = local_client(app).get("/api/creative/concepts/999/brief?brand=ridhi")
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


def test_saving_a_concept_in_demo_mode_is_refused(
    app: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Demo concepts already behave as if saved; there is nothing real yet to attach a save to."""
    monkeypatch.setenv("CREATIVE_DEMO", "true")  # never let this write to a live Supabase
    response = local_client(app).post(
        "/api/creative/concepts?brand=ridhi",
        json={"title": "A new idea"},
        headers={"X-Requested-With": "blog-ops"},
    )
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


def test_no_route_here_can_delete_a_concept(app: Any) -> None:
    """The Concepts page can save, but nothing here can delete through the API yet."""
    response = local_client(app).delete(
        "/api/creative/concepts/1", headers={"X-Requested-With": "blog-ops"}
    )
    assert response.status_code in (404, 405)


@pytest.mark.parametrize(
    ("access", "me", "manager"),
    [
        (None, None, True),  # nobody signs in on this computer
        ({"role": "admin", "auth_id": "a1"}, "a1", True),
        ({"role": "member", "auth_id": "p1", "levels": {"creators": "full"}}, "p1", False),
        (
            {"role": "member", "auth_id": "p2", "levels": {"creators": "full", "creative": "view"}},
            "p2",
            True,
        ),
        ({"role": "member", "auth_id": "p3", "levels": {"creative": "hidden"}}, "p3", False),
    ],
)
def test_a_card_is_told_who_asks(
    app: Any,
    monkeypatch: pytest.MonkeyPatch,
    access: dict[str, Any] | None,
    me: str | None,
    manager: bool,
) -> None:
    """A test's budget and sales, and approving words, need Creative Strategist access (29 Dec)."""
    from flowmerce.modules.creative import api, cards

    asked: list[Any] = []
    user = {"id": 1, "name": "x", "email": "x@example.com", "access": access}
    monkeypatch.setenv("CREATIVE_TO_MAKE", "on")
    monkeypatch.setattr(api, "require_perm", lambda *_: user)
    monkeypatch.setattr(api, "_owners", lambda _u: [])
    monkeypatch.setattr(cards, "one", lambda _b, _c, asker: asked.append(asker) or {})
    monkeypatch.setattr(
        cards, "change", lambda *a: asked.append(a[-1]) or {"history": [], "title": "t"}
    )
    client = local_client(app)
    card = "/api/creative/board/00000000-0000-4000-8000-000000000001?brand=ridhi"
    assert client.get(card).status_code == 200
    saved = client.patch(card, json={"note": "x"}, headers={"X-Requested-With": "blog-ops"})
    assert saved.status_code == 200
    assert asked == [cards.Asker(me, manager)] * 2

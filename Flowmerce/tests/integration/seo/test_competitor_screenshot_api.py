"""The Competitor ads screenshot upload through the real app (owner, 10 Dec 2026): refused while the
switch is off, refused past 2 MB while it is read, and handed to the storage helper otherwise.
Supabase Storage is replaced by a fake; nothing leaves this computer."""

from __future__ import annotations

import pytest

from flowmerce.modules.creative import screenshots
from flowmerce.modules.seo.app import create_app
from tests.fixtures.seo import local_client

H = {"X-Requested-With": "blog-ops", "Content-Type": "image/jpeg"}
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
URL = "/api/creative/competitor-ads/screenshot?brand=ridhi"


@pytest.fixture(scope="module")
def app():
    return create_app()


@pytest.fixture
def saved(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, int]]:
    calls: list[tuple[str, int]] = []

    def fake_save(store: str, data: bytes, kind: str, st: object) -> str:
        calls.append((store, len(data)))
        return "rbp/" + "a" * 32 + ".jpg"

    monkeypatch.setattr(screenshots, "save", fake_save)
    monkeypatch.setattr(screenshots, "storage", lambda: None)
    return calls


def test_switched_off_the_upload_is_refused(app, saved, monkeypatch) -> None:
    monkeypatch.delenv("CREATIVE_COMPETITOR_ADS", raising=False)
    r = local_client(app).post(URL, content=JPEG, headers=H)
    assert r.status_code == 404 and saved == []


def test_a_picture_is_handed_to_storage_in_the_brands_folder(app, saved, monkeypatch) -> None:
    monkeypatch.setenv("CREATIVE_COMPETITOR_ADS", "on")
    r = local_client(app).post(URL, content=JPEG, headers=H)
    assert r.status_code == 200 and r.json() == {"path": "rbp/" + "a" * 32 + ".jpg"}
    assert saved == [("RBP", len(JPEG))]


def test_a_body_over_2_mb_is_refused_before_storage_is_asked(app, saved, monkeypatch) -> None:
    monkeypatch.setenv("CREATIVE_COMPETITOR_ADS", "on")
    big = JPEG + b"0" * screenshots.MAX_BYTES
    r = local_client(app).post(URL, content=big, headers=H)
    assert r.status_code == 413 and saved == []


def test_an_unknown_brand_is_refused(app, saved, monkeypatch) -> None:
    monkeypatch.setenv("CREATIVE_COMPETITOR_ADS", "on")
    r = local_client(app).post(URL.replace("ridhi", "acme"), content=JPEG, headers=H)
    assert r.status_code == 400 and saved == []

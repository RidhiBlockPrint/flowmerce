"""Competitor ad screenshots (creative/screenshots.py): only real pictures under 2 MB, a new name in
the brand's folder, retries only for failures worth retrying, and no path outside our folders.
Supabase Storage is a fake transport."""

from __future__ import annotations

import httpx
import pytest

from flowmerce.modules.creative import screenshots as shots

JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBP" + b"0" * 100


def _storage(*statuses: int) -> tuple[shots.Storage, list[httpx.Request], list[float]]:
    asked: list[httpx.Request] = []
    waits: list[float] = []
    answers = iter(statuses)

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(next(answers), content=b"picture")

    st = shots.Storage(
        "https://db.example.com", "service-key", httpx.MockTransport(answer), waits.append
    )
    return st, asked, waits


@pytest.mark.parametrize(
    ("kind", "data", "ending"),
    [("image/jpeg", JPEG, "jpg"), ("image/png; x=1", PNG, "png"), ("image/webp", WEBP, "webp")],
)
def test_a_jpeg_png_or_webp_is_accepted_by_its_first_bytes(
    kind: str, data: bytes, ending: str
) -> None:
    assert shots.picture_type(kind, data) == ending


@pytest.mark.parametrize(
    ("kind", "data"), [("image/jpeg", PNG), ("image/gif", b"GIF89a"), ("text/html", b"<html>")]
)
def test_a_label_that_does_not_match_the_bytes_is_refused(kind: str, data: bytes) -> None:
    with pytest.raises(shots.ScreenshotError, match="JPEG, PNG or WebP"):
        shots.picture_type(kind, data)


def test_two_mb_is_kept_and_one_byte_more_is_refused() -> None:
    assert shots.picture_type("image/jpeg", JPEG[:4] + b"0" * (shots.MAX_BYTES - 4)) == "jpg"
    with pytest.raises(shots.ScreenshotError, match="2 MB"):
        shots.picture_type("image/jpeg", JPEG[:4] + b"0" * (shots.MAX_BYTES - 3))


def test_a_saved_picture_gets_a_new_name_in_the_brands_folder() -> None:
    st, asked, _ = _storage(200, 200)
    first = shots.save("RBP", JPEG, "image/jpeg", st)
    second = shots.save("RBP", JPEG, "image/jpeg", st)
    assert shots.PATH.fullmatch(first) and first.startswith("rbp/") and first != second
    assert asked[0].url.path == f"/storage/v1/object/competitor-ads/{first}"
    assert asked[0].headers["x-upsert"] == "false"


def test_a_server_failure_is_tried_again_after_1_then_3_seconds() -> None:
    st, asked, waits = _storage(503, 502, 200)
    shots.save("CPC", PNG, "image/png", st)
    assert len(asked) == 3 and waits == [1.0, 3.0]


def test_a_refusal_is_not_tried_again_and_names_the_picture() -> None:
    st, asked, _ = _storage(403)
    with pytest.raises(shots.StorageError, match=r"403 for picture cpc/"):
        shots.save("CPC", PNG, "image/png", st)
    assert len(asked) == 1


def test_three_server_failures_give_up() -> None:
    st, asked, _ = _storage(500, 500, 500)
    with pytest.raises(shots.StorageError):
        shots.save("RBP", JPEG, "image/jpeg", st)
    assert len(asked) == 3


def test_reading_goes_through_the_private_route_with_the_type_from_the_name() -> None:
    st, asked, _ = _storage(200)
    path = "cpc/" + "b" * 32 + ".png"
    assert shots.read(path, st) == (b"picture", "image/png")
    assert asked[0].url.path == f"/storage/v1/object/authenticated/competitor-ads/{path}"


@pytest.mark.parametrize(
    "path", ["rbp/../../etc/passwd", "other/" + "a" * 32 + ".jpg", "rbp/" + "a" * 32 + ".gif"]
)
def test_a_path_outside_our_folders_is_never_asked_for(path: str) -> None:
    st, asked, _ = _storage(200)
    with pytest.raises(shots.ScreenshotError):
        shots.read(path, st)
    assert asked == []


def test_without_supabase_settings_nothing_is_sent() -> None:
    with pytest.raises(shots.StorageError, match="not configured"):
        shots.save("RBP", JPEG, "image/jpeg", shots.Storage("", ""))


def test_a_retry_refused_with_409_counts_as_saved() -> None:
    # The first attempt stored it but its answer was lost (here: a 503); the retry finds it.
    st, asked, _ = _storage(503, 409)
    assert shots.PATH.fullmatch(shots.save("RBP", JPEG, "image/jpeg", st))
    assert len(asked) == 2


def test_a_retry_refused_with_supabases_400_duplicate_counts_as_saved() -> None:
    answers = iter([503, 400])

    def answer(request: httpx.Request) -> httpx.Response:
        return httpx.Response(next(answers), json={"statusCode": "409", "error": "Duplicate"})

    st = shots.Storage("https://db.example.com", "k", httpx.MockTransport(answer), lambda _s: None)
    assert shots.PATH.fullmatch(shots.save("RBP", JPEG, "image/jpeg", st))


def test_a_duplicate_on_the_first_attempt_is_a_failure() -> None:
    st, _, _ = _storage(409)
    with pytest.raises(shots.StorageError, match="409"):
        shots.save("RBP", JPEG, "image/jpeg", st)

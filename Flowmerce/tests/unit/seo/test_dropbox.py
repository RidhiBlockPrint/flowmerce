"""Dropbox archive of the AI pictures (integrations/dropbox.py, services/dropbox_archive.py). Owner request 2026-12-01:
a Dropbox folder for the blogs' AI-generated images. No network: Dropbox is replaced by a stand-in."""
import json

import httpx
import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import get
from flowmerce.modules.seo.integrations import dropbox
from flowmerce.modules.seo.services import dropbox_archive


@pytest.fixture
def dbx(ai_env, monkeypatch):
    """A connected Dropbox that answers from a table: url fragment -> function(call) -> response. Every call is recorded."""
    calls: list[dict] = []
    answers: dict = {}
    for k, v in (("dropbox_app_key", "key"), ("dropbox_app_secret", "secret"), ("dropbox_refresh_token", "refresh"),
                 ("dropbox_blog_folder", "/Flowmerce Blog Images")):
        monkeypatch.setattr(config, k, v)
    dropbox.reset()

    def post(url, **kw):
        calls.append({"url": url, **kw})
        for frag, fn in answers.items():
            if frag in url:
                return fn(kw)
        if "oauth2/token" in url:
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 14400})
        if "create_folder" in url:
            return httpx.Response(200, json={"metadata": {}})
        if "files/upload" in url:
            return httpx.Response(200, json={"path_display": json.loads(kw["headers"]["Dropbox-API-Arg"])["path"]})
        return httpx.Response(200, json={"name": {"display_name": "Ravi Kumar"}, "email": "ravi@example.com"})

    monkeypatch.setattr(httpx, "post", post)
    yield calls, answers
    dropbox.reset()
    from flowmerce.modules.seo.db import run
    run("DELETE FROM integration_status WHERE key = 'dropbox'")
    run("DELETE FROM audit_log WHERE summary LIKE '%Dropbox%'")


def _folders(calls):
    return [c["json"]["path"] for c in calls if "create_folder" in c["url"]]


def _uploads(calls):
    return [json.loads(c["headers"]["Dropbox-API-Arg"])["path"] for c in calls if "files/upload" in c["url"]]


def test_a_picture_is_saved_in_a_folder_per_brand_and_month_and_the_folders_are_made_once(dbx):
    calls, _ = dbx
    path = dropbox_archive.archive("ridhi", "tablecloth-size-guide-scene-1.jpg", b"\xff\xd8\xff pic")
    month = dropbox_archive.folder_for("ridhi").rsplit("/", 1)[1]
    assert _folders(calls) == ["/Flowmerce Blog Images", "/Flowmerce Blog Images/Ridhi Block Print", f"/Flowmerce Blog Images/Ridhi Block Print/{month}"]
    assert path == f"/Flowmerce Blog Images/Ridhi Block Print/{month}/tablecloth-size-guide-scene-1.jpg"
    token = next(c for c in calls if "oauth2/token" in c["url"])
    assert token["data"]["grant_type"] == "refresh_token" and token["data"]["refresh_token"] == "refresh" and token["auth"] == ("key", "secret")
    assert next(c for c in calls if "files/upload" in c["url"])["headers"]["Authorization"] == "Bearer tok"
    dropbox_archive.archive("ridhi", "second.jpg", b"pic")                  # the token and the folders are reused
    assert len(_folders(calls)) == 3 and len(_uploads(calls)) == 2 and sum("oauth2/token" in c["url"] for c in calls) == 1
    st = get("SELECT status, details_json FROM integration_status WHERE key = 'dropbox' AND brand_id = 'ridhi'")
    assert st["status"] == "connected" and "second.jpg" in st["details_json"]


def test_each_brand_has_its_own_folder(dbx):
    calls, _ = dbx
    dropbox_archive.archive("cpc", "quilt.jpg", b"pic")
    assert "/Flowmerce Blog Images/Cotton Print Club/" in _uploads(calls)[0]


def test_nothing_is_sent_while_dropbox_is_not_connected(dbx, monkeypatch):
    calls, _ = dbx
    monkeypatch.setattr(config, "dropbox_refresh_token", "")
    assert dropbox_archive.archive("ridhi", "x.jpg", b"pic") == "" and calls == []
    assert dropbox.status()["configured"] is False and "DROPBOX_REFRESH_TOKEN" in dropbox.status()["setup"]


def test_a_folder_that_exists_is_fine_but_other_folder_errors_are_not(dbx):
    calls, answers = dbx
    answers["create_folder"] = lambda kw: httpx.Response(409, json={"error_summary": "path/conflict/folder/.."})
    assert dropbox_archive.archive("ridhi", "x.jpg", b"pic").endswith("/x.jpg")
    dropbox.reset()
    answers["create_folder"] = lambda kw: httpx.Response(409, json={"error_summary": "path/no_write_permission/.."})
    assert dropbox_archive.archive("ridhi", "y.jpg", b"pic") == ""
    assert "no_write_permission" in get("SELECT last_error FROM integration_status WHERE key = 'dropbox'")["last_error"]


def test_a_dropbox_failure_never_stops_the_blog_and_is_shown_on_the_integrations_page(dbx):
    calls, answers = dbx
    answers["files/upload"] = lambda kw: httpx.Response(409, json={"error_summary": "path/insufficient_space/.."})
    assert dropbox_archive.archive("ridhi", "x.jpg", b"pic") == ""            # returns, never raises
    st = get("SELECT status, last_error FROM integration_status WHERE key = 'dropbox' AND brand_id = 'ridhi'")
    assert st["status"] == "error" and "out of space" in st["last_error"]
    answers["files/upload"] = lambda kw: httpx.Response(403, json={"error_summary": "missing_scope/.."})
    assert dropbox_archive.archive("ridhi", "z.jpg", b"pic") == ""
    assert "files.content.write" in get("SELECT last_error FROM integration_status WHERE key = 'dropbox'")["last_error"]
    answers["files/upload"] = lambda kw: (_ for _ in ()).throw(httpx.ConnectError("down"))
    assert dropbox_archive.archive("ridhi", "w.jpg", b"pic") == ""


def test_a_missing_permission_is_explained_even_when_dropbox_answers_in_plain_text(dbx):
    # Seen on the first real connection (2026-12-01): HTTP 400 with a text body, not JSON.
    _, answers = dbx
    answers["create_folder"] = lambda kw: httpx.Response(400, text="Error in call to API function \"files/create_folder_v2\": Your app "
                                                                  "is not permitted to access this endpoint because it does not have the required scope 'files.content.write'.")
    with pytest.raises(dropbox.DropboxError) as e:
        dropbox.ensure_folder("/Flowmerce Blog Images")
    assert e.value.kind == "scope" and "files.content.write" in str(e.value) and "dropbox_connect.py" in str(e.value)


def test_a_missing_permission_answered_as_401_is_explained_not_retried(dbx):
    # Seen on the real connection (2026-12-01): HTTP 401 with error_summary "missing_scope/". A new token cannot fix it.
    calls, answers = dbx
    answers["create_folder"] = lambda kw: httpx.Response(401, json={"error": {".tag": "missing_scope", "required_scope": "files.content.write"},
                                                                  "error_summary": "missing_scope/"})
    with pytest.raises(dropbox.DropboxError) as e:
        dropbox.ensure_folder("/Flowmerce Blog Images")
    assert e.value.kind == "scope" and "files.content.write" in str(e.value)
    assert sum("oauth2/token" in c["url"] for c in calls) == 1


def test_an_expired_access_token_is_replaced_once(dbx):
    calls, answers = dbx
    state = {"n": 0}

    def folder(kw):
        state["n"] += 1
        return httpx.Response(401, json={"error_summary": "expired_access_token/"}) if state["n"] == 1 else httpx.Response(200, json={})

    answers["create_folder"] = folder
    assert dropbox_archive.archive("ridhi", "x.jpg", b"pic").endswith("/x.jpg")
    assert sum("oauth2/token" in c["url"] for c in calls) == 2


def test_a_refused_refresh_token_is_explained(dbx):
    _, answers = dbx
    answers["oauth2/token"] = lambda kw: httpx.Response(400, json={"error": "invalid_grant"})
    with pytest.raises(dropbox.DropboxError) as e:
        dropbox.account()
    assert e.value.kind == "auth" and "dropbox_connect.py" in str(e.value)


def test_the_connection_check_says_who_it_is_signed_in_as(dbx):
    assert dropbox.account() == {"name": "Ravi Kumar", "email": "ravi@example.com"}


def test_folder_and_file_names_are_made_safe(dbx):
    calls, _ = dbx
    for bad in ("/", "", "/a/../b", "/a\\b"):
        with pytest.raises(dropbox.DropboxError):
            dropbox.clean_folder(bad)
    assert dropbox.clean_folder("Flowmerce Blog Images/") == "/Flowmerce Blog Images"
    assert dropbox_archive._safe("a/b:c?.jpg") == "a-b-c-.jpg" and dropbox_archive._safe("..") == "picture"
    dropbox_archive.archive("ridhi", "café-résumé.jpg", b"pic")      # a header must be ASCII: non-ASCII is escaped
    assert next(c for c in calls if "files/upload" in c["url"])["headers"]["Dropbox-API-Arg"].isascii()
    with pytest.raises(dropbox.DropboxError):
        dropbox.upload("/x.jpg", b"")

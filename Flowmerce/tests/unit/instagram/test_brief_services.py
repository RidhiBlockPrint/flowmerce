"""The helpers an edit brief uses: Google's video helper, a Dropbox folder of clips, and Claude's
limit on the clock. The network is a stand-in."""

from __future__ import annotations

import contextlib
import json
import socket
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any

import anthropic
import httpx
import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import claude, dropbox, gemini_video
from flowmerce.modules.seo.integrations.gemini_video import Copied, GeminiVideoError, Look

MB = 1024 * 1024


@pytest.fixture(autouse=True)
def _keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "gemini_api_key", "test-key")
    monkeypatch.setattr(dropbox, "_access_token", lambda force=False: "tok")


# ---------------------------------------------------------------------------------------- Google
def test_a_clip_is_passed_on_in_pieces_of_eight_megabytes(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[tuple[str, str, int]] = []

    def request(method: str, url: str, **kw: Any) -> httpx.Response:
        head = kw["headers"]
        if head.get("X-Goog-Upload-Command") == "start":
            assert head["X-Goog-Upload-Header-Content-Length"] == str(20 * MB)
            assert head["X-Goog-Upload-Header-Content-Type"] == "video/quicktime"
            return httpx.Response(200, headers={"x-goog-upload-url": "https://up.example/1"})
        at = (head["X-Goog-Upload-Command"], head["X-Goog-Upload-Offset"], len(kw["content"]))
        sent.append(at)
        return httpx.Response(200, json={"file": {"name": "files/abc"}})

    monkeypatch.setattr(httpx, "request", request)
    uneven = [b"a" * (5 * MB)] * 4
    assert gemini_video.copy_in("IMG_1.MOV", 20 * MB, uneven) == "files/abc"
    assert sent == [
        ("upload", "0", 8 * MB),
        ("upload", str(8 * MB), 8 * MB),
        ("upload, finalize", str(16 * MB), 4 * MB),
    ]


def test_a_clip_that_breaks_off_is_not_used(monkeypatch: pytest.MonkeyPatch) -> None:
    answer = httpx.Response(200, json={}, headers={"x-goog-upload-url": "https://up.example/1"})
    monkeypatch.setattr(httpx, "request", lambda *a, **kw: answer)
    with pytest.raises(GeminiVideoError, match="broke off"):
        gemini_video.copy_in("a.mp4", 100, [b"x" * 40])


@pytest.mark.parametrize(
    ("said", "seconds"),
    [({"videoDuration": "3.5s"}, 3.5), ({"videoDuration": "?"}, 0.0), ({}, 0.0)],
)
def test_google_may_know_the_length(
    monkeypatch: pytest.MonkeyPatch, said: dict[str, str], seconds: float
) -> None:
    file = {"state": "ACTIVE", "uri": "u", "mimeType": "video/mp4", "videoMetadata": said}
    monkeypatch.setattr(httpx, "request", lambda *a, **kw: httpx.Response(200, json=file))
    assert gemini_video.ready("files/abc").seconds == seconds


class Answering:
    """httpx.stream with one answer."""

    def __init__(self, status: int, body: Any) -> None:
        self.status_code, self.body = status, json.dumps(body).encode()
        self.sent: list[dict[str, Any]] = []

    def __call__(self, method: str, url: str, **kw: Any) -> Answering:
        self.sent.append(kw)
        return self

    def __enter__(self) -> Answering:
        return self

    def __exit__(self, *_: Any) -> None:
        pass

    def read(self) -> bytes:
        return self.body


def answered(text: str, stop: str = "STOP") -> dict[str, Any]:
    return {
        "candidates": [{"finishReason": stop, "content": {"parts": [
            {"text": "thinking {", "thought": True}, {"text": text}]}}],
        "usageMetadata": {"promptTokenCount": 100_000, "candidatesTokenCount": 9_000,
                          "thoughtsTokenCount": 1_000},
    }  # fmt: skip


def ask(monkeypatch: pytest.MonkeyPatch, answer: Answering) -> tuple[Any, float]:
    monkeypatch.setattr(httpx, "stream", answer)
    looks = [Look("Clip C1", Copied("f", "uri", "video/mp4", 9.0), 24, 1.5, 3.25)]
    return gemini_video.ask("gemini-3.8-flash", looks, "What happens?", 10_000)


def test_a_question_names_the_stretch_and_counts_the_thinking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    answer = Answering(200, answered('{"clips": []}\n```'))  # stray marks after the answer
    data, usd = ask(monkeypatch, answer)
    assert (data, usd) == ({"clips": []}, pytest.approx(0.15 + 0.075))
    body = answer.sent[0]["json"]
    assert body["contents"][0]["parts"][1]["videoMetadata"] == {
        "fps": 24,
        "startOffset": "1.50s",
        "endOffset": "3.25s",
    }
    assert body["generationConfig"]["maxOutputTokens"] == 10_000


@pytest.mark.parametrize(("text", "stop"), [('{"clips": [', "MAX_TOKENS"), ("sorry", "STOP")])
def test_a_cut_off_answer_is_no_answer_but_is_paid(
    monkeypatch: pytest.MonkeyPatch, text: str, stop: str
) -> None:
    data, usd = ask(monkeypatch, Answering(200, answered(text, stop)))
    assert data is None
    assert usd > 0


def test_a_refused_question_is_not_paid(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(GeminiVideoError) as e:
        ask(monkeypatch, Answering(429, {}))
    assert not e.value.paid


class Trickle:
    """A connection that keeps sending a byte for 10 seconds or more, on a real socket."""

    status_code = 200

    def __init__(self) -> None:
        self.here, self.there = socket.socketpair()
        self.extensions = {"network_stream": SimpleNamespace(get_extra_info=lambda _: self.here)}
        self.closed = False

    def __call__(self, *_: Any, **__: Any) -> Trickle:
        return self

    def __enter__(self) -> Trickle:
        return self

    def __exit__(self, *_: Any) -> None:
        self.closed = True
        self.here.close()
        self.there.close()

    def read(self) -> bytes:
        got = b""
        try:
            while (piece := self._next()) and len(got) < 1000:  # an end, should nobody cut it
                got += piece
                time.sleep(0.01)
        except OSError as e:
            raise httpx.ReadError(str(e)) from e
        return got

    def _next(self) -> bytes:
        self.there.send(b" ")
        return self.here.recv(1)


def test_google_is_cut_off_on_the_clock_while_it_still_sends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gemini_video, "ASK_SECONDS", 0.3)
    answer: Any = Trickle()
    monkeypatch.setattr(httpx, "stream", answer)
    before = time.monotonic()
    with pytest.raises(GeminiVideoError) as e:
        gemini_video.ask("gemini-3.8-flash", [], "What happens?", 10_000)
    assert e.value.paid
    assert answer.closed
    assert time.monotonic() - before < 5


# --------------------------------------------------------------------------------------- Dropbox
@pytest.mark.parametrize(
    ("url", "is_folder"),
    [
        ("https://www.dropbox.com/scl/fo/abc/x?rlkey=1", True),
        ("https://www.dropbox.com/home/Reels/28%20Dec", True),
        ("https://www.dropbox.com/scl/fi/abc/one.mov", False),
        ("https://dropbox.com.evil.example/scl/fo/abc", False),
        ("https://evil.example/www.dropbox.com/scl/fo/abc", False),
        ("http://www.dropbox.com/scl/fo/abc", False),
        ("", False),
    ],
)
def test_only_a_dropbox_folder_counts(url: str, is_folder: bool) -> None:
    assert dropbox.is_folder_link(url) is is_folder


def test_the_videos_of_a_linked_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    bodies: list[Any] = []

    def file(name: str, **more: Any) -> dict[str, Any]:
        return {
            ".tag": "file",
            "id": f"id:{name}",
            "name": name,
            "size": 5,
            "content_hash": "h",
            **more,
        }  # noqa: E501

    def send(url: str, body: Any = None, **_: Any) -> httpx.Response:
        bodies.append(body)
        if url.endswith("continue"):
            return httpx.Response(200, json={"entries": [file("a.MOV")], "has_more": False})
        entries = [file("b.mp4"), file("notes.txt"), {".tag": "folder", "name": "old.mov"}]
        return httpx.Response(200, json={"entries": entries, "has_more": True, "cursor": "c"})

    monkeypatch.setattr(dropbox, "_send", send)
    link = "https://www.dropbox.com/scl/fo/abc/x?rlkey=1"
    assert [v["name"] for v in dropbox.videos_in(link)] == ["a.MOV", "b.mp4"]
    assert bodies[0]["shared_link"] == {"url": link}
    dropbox.videos_in("https://www.dropbox.com/home/Reels/28%20Dec")
    assert bodies[2]["path"] == "/Reels/28 Dec"
    assert "shared_link" not in bodies[2]


def test_dropbox_gives_a_length_in_milliseconds_or_none(monkeypatch: pytest.MonkeyPatch) -> None:
    media = {"media_info": {".tag": "metadata", "metadata": {"duration": 3500}}}
    monkeypatch.setattr(
        dropbox, "_send", lambda *a, **kw: httpx.Response(200, json={"content_hash": "h", **media})
    )
    assert dropbox.video_details("id:1") == {"hash": "h", "seconds": 3.5}
    media = {"media_info": {".tag": "pending"}}
    assert dropbox.video_details("id:1") == {"hash": "h", "seconds": None}


@pytest.mark.parametrize(("sends", "ok"), [("confirmed", True), ("another", False)])
def test_only_the_confirmed_file_is_passed_on(
    monkeypatch: pytest.MonkeyPatch, sends: str, ok: bool
) -> None:
    head = {"dropbox-api-result": json.dumps({"content_hash": sends})}
    answer = httpx.Response(200, headers=head, content=b"abc")
    monkeypatch.setattr(httpx, "stream", lambda *a, **kw: contextlib.nullcontext(answer))
    if ok:
        with dropbox.pieces("id:1", 2, "confirmed") as pieces:
            assert b"".join(pieces) == b"abc"
    else:
        with (
            pytest.raises(dropbox.DropboxError, match="replaced"),
            dropbox.pieces("id:1", 2, "confirmed"),
        ):
            pytest.fail("a changed clip was passed on")


# ---------------------------------------------------------------------------------------- Claude
START = {"type": "message_start", "message": {
    "id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-5", "content": [],
    "stop_reason": None, "stop_sequence": None,
    "usage": {"input_tokens": 1, "output_tokens": 1}}}  # fmt: skip
TEXT = [
    {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
    {"type": "content_block_delta", "index": 0,
     "delta": {"type": "text_delta", "text": '{"ok": 1}'}},
    {"type": "content_block_stop", "index": 0},
    {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None},
     "usage": {"output_tokens": 2}},
    {"type": "message_stop"},
]  # fmt: skip


@pytest.fixture
def claude_says(monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    """Claude's own library against a server on this computer that says these events, then either
    ends, breaks off, or keeps saying that it is still there."""
    asked: list[str] = []
    servers: list[ThreadingHTTPServer] = []

    def says(events: list[Any], then: str) -> list[str]:
        class Claude(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                self.rfile.read(int(self.headers["Content-Length"]))
                asked.append(self.path)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                if then == "breaks off":
                    self.send_header("Content-Length", "99999")
                self.end_headers()
                for e in events:
                    self._say(e)
                until = time.monotonic() + 10
                with contextlib.suppress(OSError):
                    while then == "still there" and time.monotonic() < until:
                        self._say({"type": "ping"})
                        time.sleep(0.02)

            def _say(self, event: dict[str, Any]) -> None:
                line = f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
                self.wfile.write(line.encode())

            def log_message(self, *_: Any) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Claude)
        servers.append(server)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        address = f"http://127.0.0.1:{server.server_port}"
        client = anthropic.Anthropic(api_key="test", base_url=address, max_retries=0)
        monkeypatch.setattr(claude, "_get_client", lambda: client)
        monkeypatch.setattr(config, "claude_fallbacks", False)
        return asked

    yield says
    for server in servers:
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("events", [[START], [START, *TEXT[:2]]])
def test_claude_is_cut_off_on_the_clock_while_it_still_says_it_is_there(
    claude_says: Any, events: list[Any]
) -> None:
    asked = claude_says(events, "still there")
    before = time.monotonic()
    with pytest.raises(claude.ClaudeError, match="did not finish in time") as e:
        claude._structured("s", "p", {}, "medium", within=0.5)
    assert e.value.ambiguous
    assert time.monotonic() - before < 5
    assert len(asked) == 1


@pytest.mark.parametrize("within", [None, 30.0])
def test_a_line_that_drops_is_told_in_words_and_never_asked_twice(
    claude_says: Any, monkeypatch: pytest.MonkeyPatch, within: float | None
) -> None:
    # None is every blog and tagging call: repeating a half-given answer could be charged twice.
    monkeypatch.setattr(claude.time, "sleep", lambda _: None)
    asked = claude_says([START], "breaks off")
    with pytest.raises(claude.ClaudeError, match="broke off") as e:
        claude._structured("s", "p", {}, "medium", within=within)
    assert (e.value.kind, e.value.ambiguous, len(asked)) == ("timeout", True, 1)


@pytest.mark.parametrize("within", [None, 30.0])
def test_claude_within_its_time_answers_as_before(claude_says: Any, within: float | None) -> None:
    claude_says([START, *TEXT], "ends")
    assert claude._structured("s", "p", {}, "medium", within=within)[0] == {"ok": 1}

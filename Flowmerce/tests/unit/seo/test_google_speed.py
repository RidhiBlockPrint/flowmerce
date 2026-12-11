"""Google's PageSpeed Insights and Chrome UX Report calls (seo/integrations/google.py; CRO Site
health, owner 10 Dec 2026): the key travels in a header and never in the address, a lab test that
times out is not asked again, failures worth retrying get growing pauses, and every error names the
page. No network: httpx answers from a fake transport."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from flowmerce.modules.seo.integrations import google

KEY = "AIza-test-key"


def answering(*answers: httpx.Response | Exception) -> tuple[httpx.MockTransport, list[httpx.Request]]:
    """A Google that gives `answers` in turn; the requests it saw are kept."""
    seen: list[httpx.Request] = []
    queue = list(answers)

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        got = queue.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    return httpx.MockTransport(handle), seen


@pytest.fixture(autouse=True)
def no_service_account(monkeypatch: pytest.MonkeyPatch) -> None:
    """A key call must never ask for a service-account token."""

    def refuse(scope: str) -> str:
        raise AssertionError("a key call asked for a service-account token")

    monkeypatch.setattr(google, "_token", refuse)


def test_a_lab_test_sends_the_key_in_a_header_and_never_in_the_address() -> None:
    transport, seen = answering(httpx.Response(200, json={"lighthouseResult": {}}))
    got = google.pagespeed_run("https://ridhi.example/products/a", "mobile", KEY, "ridhi /products/a",
                               google.Hooks(transport, lambda s: None))
    assert got == {"lighthouseResult": {}}
    req = seen[0]
    assert req.method == "GET" and req.headers["X-Goog-Api-Key"] == KEY
    assert KEY not in str(req.url) and "authorization" not in req.headers
    assert dict(req.url.params) == {"url": "https://ridhi.example/products/a", "strategy": "mobile",
                                    "category": "performance"}


def test_a_lab_test_that_times_out_is_not_asked_again_and_names_the_page() -> None:
    transport, seen = answering(httpx.ReadTimeout("slow"), httpx.Response(200, json={}))
    pauses: list[float] = []
    with pytest.raises(google.GoogleApiError) as e:
        google.pagespeed_run("https://ridhi.example/", "mobile", KEY, "ridhi /", google.Hooks(transport, pauses.append))
    assert e.value.state == "timeout" and len(seen) == 1 and pauses == []
    assert "ridhi /" in e.value.message and "180 s" in e.value.message


def test_a_lab_test_that_cannot_connect_is_a_network_failure_and_asked_again() -> None:
    transport, seen = answering(httpx.ConnectTimeout("no route"), httpx.Response(200, json={"ok": 1}))
    pauses: list[float] = []
    got = google.pagespeed_run("https://ridhi.example/", "mobile", KEY, "ridhi /", google.Hooks(transport, pauses.append))
    assert got == {"ok": 1} and len(seen) == 2 and pauses == [5.0]


def test_the_key_is_never_printed_with_the_call() -> None:
    call = google.GoogleCall("PageSpeed", "", "https://x", "ridhi /", None, api_key=KEY)
    assert KEY not in repr(call)


def test_a_lab_test_server_error_is_asked_again_with_growing_pauses() -> None:
    transport, seen = answering(*[httpx.Response(500, json={"error": {"message": "Lighthouse failed"}})] * 3)
    pauses: list[float] = []
    with pytest.raises(google.GoogleApiError) as e:
        google.pagespeed_run("https://ridhi.example/", "desktop", KEY, "ridhi /", google.Hooks(transport, pauses.append))
    assert e.value.state == "server_error" and len(seen) == 3 and pauses == [5.0, 20.0]
    assert "PageSpeed answered 500 for ridhi /" in e.value.message


@pytest.mark.parametrize(("status", "state"), [(400, "error"), (403, "refused"), (429, "quota")])
def test_a_refused_key_or_the_quota_is_not_asked_again(status: int, state: str) -> None:
    transport, seen = answering(httpx.Response(status, json={"error": {"message": "no"}}))
    with pytest.raises(google.GoogleApiError) as e:
        google.pagespeed_run("https://ridhi.example/", "mobile", KEY, "ridhi /", google.Hooks(transport, lambda s: None))
    assert e.value.state == state and len(seen) == 1 and KEY not in e.value.message


def test_the_visitor_report_asks_by_website_and_device_with_the_key_in_a_header() -> None:
    transport, seen = answering(httpx.Response(200, json={"record": {"metrics": {}}}))
    got = google.crux_record("https://ridhi.example", "PHONE", KEY, "ridhi phone", google.Hooks(transport, lambda s: None))
    assert got == {"record": {"metrics": {}}}
    req = seen[0]
    assert req.method == "POST" and req.headers["X-Goog-Api-Key"] == KEY and KEY not in str(req.url)
    body: dict[str, Any] = json.loads(req.content)
    assert body == {"origin": "https://ridhi.example", "formFactor": "PHONE"}


def test_a_website_google_has_too_few_visits_for_gives_none() -> None:
    transport, seen = answering(httpx.Response(404, json={"error": {"message": "chrome ux report data not found"}}))
    assert google.crux_record("https://tiny.example", "DESKTOP", KEY, "tiny", google.Hooks(transport, lambda s: None)) is None
    assert len(seen) == 1


def test_a_slow_visitor_report_is_not_asked_again() -> None:
    transport, seen = answering(httpx.ReadTimeout("slow"), httpx.Response(200, json={"record": {}}))
    with pytest.raises(google.GoogleApiError) as e:
        google.crux_record("https://ridhi.example", "PHONE", KEY, "ridhi", google.Hooks(transport, lambda s: None))
    assert e.value.state == "timeout" and len(seen) == 1 and "30 s" in e.value.message


def test_the_visitor_report_is_asked_again_after_a_network_failure() -> None:
    transport, seen = answering(httpx.ConnectError("down"), httpx.Response(200, json={"record": {}}))
    pauses: list[float] = []
    assert google.crux_record("https://ridhi.example", "PHONE", KEY, "ridhi", google.Hooks(transport, pauses.append)) == {"record": {}}
    assert len(seen) == 2 and pauses == [5.0]


def test_ga4_still_asks_again_after_a_time_out(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(google, "_token", lambda scope: "google-token")
    transport, seen = answering(httpx.ReadTimeout("slow"), httpx.Response(200, json={"rowCount": 0}))
    pauses: list[float] = []
    got = google.ga4_run_report(google.config.brands["ridhi"], {}, google.Hooks(transport, pauses.append))
    assert got == {"rowCount": 0} and len(seen) == 2 and pauses == [5.0]
    assert seen[0].headers["authorization"] == "Bearer google-token" and "x-goog-api-key" not in seen[0].headers

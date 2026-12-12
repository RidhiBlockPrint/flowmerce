"""Google's Chrome UX Report history call (seo/integrations/google.py, Competitors 10 Dec 2026): the
key goes in a header, never the address; too few visitors is 'not_found'; a refused key is not
tried again; a server failure is. Google is a fake transport."""

from __future__ import annotations

import json

import httpx
import pytest

from flowmerce.modules.seo.integrations import google

SITE = "https://www.example.com"


def _hooks(*statuses: int) -> tuple[google.Hooks, list[httpx.Request], list[float]]:
    asked: list[httpx.Request] = []
    pauses: list[float] = []
    answers = iter(statuses)

    def answer(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        status = next(answers)
        return httpx.Response(
            status, json={"record": {}} if status == 200 else {"error": {"message": "no"}}
        )

    return google.Hooks(httpx.MockTransport(answer), pauses.append), asked, pauses


def test_the_key_goes_in_a_header_and_never_in_the_address() -> None:
    hooks, asked, _ = _hooks(200)
    assert google.crux_history("secret-key", SITE, "PHONE", hooks) == {"record": {}}
    sent = asked[0]
    assert sent.headers["X-goog-api-key"] == "secret-key" and "Authorization" not in sent.headers
    assert "secret-key" not in str(sent.url)
    assert json.loads(sent.content) == {
        "origin": SITE,
        "formFactor": "PHONE",
        "metrics": [
            "largest_contentful_paint",
            "interaction_to_next_paint",
            "cumulative_layout_shift",
        ],
    }


def test_too_few_visitors_is_not_found_and_names_the_website() -> None:
    hooks, asked, _ = _hooks(404)
    with pytest.raises(google.GoogleApiError) as e:
        google.crux_history("k", SITE, "DESKTOP", hooks)
    assert e.value.state == "not_found" and SITE in e.value.message and len(asked) == 1


@pytest.mark.parametrize(("status", "state"), [(403, "refused"), (429, "quota")])
def test_a_refused_key_or_the_quota_is_not_tried_again(status: int, state: str) -> None:
    hooks, asked, _ = _hooks(status)
    with pytest.raises(google.GoogleApiError) as e:
        google.crux_history("k", SITE, "PHONE", hooks)
    assert e.value.state == state and len(asked) == 1


def test_a_server_failure_is_tried_again() -> None:
    hooks, asked, pauses = _hooks(503, 200)
    google.crux_history("k", SITE, "PHONE", hooks)
    assert len(asked) == 2 and len(pauses) == 1

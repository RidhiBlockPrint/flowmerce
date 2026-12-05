"""image_gen._post: a refused GEMINI_API_KEY says which problem it is, in words a person can act on."""
import httpx
import pytest

from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.integrations import image_gen


def _google(code, status, reason, message):
    return [{"error": {"code": code, "message": message, "status": status, "details": [
        {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason, "domain": "googleapis.com"}]}}]


def _refused(monkeypatch, code, body):
    monkeypatch.setattr(config, "gemini_api_key", "AIzaSyEXAMPLEEXAMPLEEXAMPLEWXYZ")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(code, json=body))
    with pytest.raises(image_gen.ImageGenError) as e:
        image_gen._post("https://example.invalid", {}, {})
    return e.value


@pytest.mark.parametrize("code, status, reason, message, words", [
    (400, "INVALID_ARGUMENT", "API_KEY_INVALID", "API key not valid. Please pass a valid API key.", "not a valid key"),
    (403, "PERMISSION_DENIED", "API_KEY_IP_ADDRESS_BLOCKED", "Requests from this IP are blocked.", "certain IP addresses"),
    (403, "PERMISSION_DENIED", "API_KEY_HTTP_REFERRER_BLOCKED", "Requests from referer <empty> are blocked.", "certain websites"),
    (403, "PERMISSION_DENIED", "API_KEY_SERVICE_BLOCKED", "Requests to this API are blocked.", "limited to other Google APIs"),
    (403, "PERMISSION_DENIED", "SERVICE_DISABLED", "Generative Language API has not been used in project 1.", "switched off"),
    (403, "PERMISSION_DENIED", "ACCESS_DENIED", "Permission denied on the service.", "Permission denied on the service. (ACCESS_DENIED)"),
])
def test_each_key_problem_is_named(monkeypatch, code, status, reason, message, words):
    err = _refused(monkeypatch, code, _google(code, status, reason, message))
    assert err.kind == "auth" and words in str(err)
    assert "“…WXYZ”" in str(err) and "EXAMPLE" not in str(err)     # only the last 4 characters, to compare keys


def test_a_bad_request_that_is_not_about_the_key_stays_a_refused_request(monkeypatch):
    err = _refused(monkeypatch, 400, _google(400, "INVALID_ARGUMENT", "", "Unsupported aspect ratio."))
    assert err.kind == "invalid_request" and "Unsupported aspect ratio" in str(err)

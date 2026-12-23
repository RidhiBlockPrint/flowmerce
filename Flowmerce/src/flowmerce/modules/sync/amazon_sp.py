"""Asking Amazon's Selling Partner API: reads for the sync jobs (MCF orders, FBA stock), and writes
for two screens, kept apart:
- Instagram > Gift orders (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md, L1): `quote`,
  `create_gift_order` and `cancel_gift_order`. `check_write` refuses any of them for an order that
  is not a gift (RBP-GIFT-... or CPC-GIFT-...), so gifts can never touch a customer's MCF order.
- Shipping > Send to Amazon (shipping/mcf_send.py): `post`, which previews and creates customers'
  MCF orders behind the SHIPPING_MCF_SEND switch and an admin's confirm. It has no other caller.

Login: each store's Login-with-Amazon keys, AMAZON_RBP_CLIENT_ID / _CLIENT_SECRET / _REFRESH_TOKEN
for Ridhi and AMAZON_CPC_... for Cotton Print Club. The Firebase backend kept the same keys as
SP_* (Ridhi) and CPC_* (CPC); Flowmerce names them after Amazon so they are not mistaken for the
Shopify ones. The access token lives in memory only, until 5 minutes before it runs out.

Gentle on Amazon's limits (MCF and FBA allow about 2 calls a second): GAP_SECONDS between calls
of one store. "Too many calls" (429) waits Amazon's Retry-After; that, a server error (5xx) or a
network failure is asked again, TRIES times in all, waiting a little longer each time, as the
Firebase backend did. Every call has a time limit. Amazon has no daily call limit for these.
Creating a gift order is the exception: it is sent ONCE, as a lost answer may hide a placed order.

Errors: a refusal raises AmazonError, which names what was asked and Amazon's own reason (never a
key); 400 and 404 mean "Amazon has nothing for this" (`gone`). Amazon's reason for a refused gift
can repeat its delivery address, so callers show it to the sender but never log or store it.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger(__name__)

LWA_URL = "https://api.amazon.com/auth/o2/token"
SP_HOST = "https://sellingpartnerapi-na.amazon.com"  # North America (amazon.com)
GAP_SECONDS = 0.55
TIMEOUT_SECONDS = 30.0
TRIES = 5
WAIT_SECONDS = 2.5  # waits 2.5, 5, 7.5, 10 s between tries
MAX_WAIT_SECONDS = 30.0
TOKEN_SPARE_SECONDS = 300
TOKEN_LIFE_SECONDS = 3600
REASON_CHARS = 200
WORTH_ASKING_AGAIN = {429, 500, 502, 503, 504}
GONE = {400, 404}
KEY_NAMES = ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")
MCF_ORDERS = "/fba/outbound/2020-07-01/fulfillmentOrders"
MCF_PREVIEW = f"{MCF_ORDERS}/preview"
# A gift order's number (instagram/gifts.order_ref). Customers' MCF orders never look like this.
GIFT_NUMBER = re.compile(r"(RBP|CPC)-GIFT-[0-9]{8}-[0-9]{2,3}")

_tokens: dict[str, tuple[str, float]] = {}  # login -> (token, valid until), shared by all runs


@dataclass(frozen=True)
class AmazonLogin:
    client_id: str
    client_secret: str
    refresh_token: str


def amazon_login(store: str) -> AmazonLogin | None:
    """The store's Amazon keys; None when any of the three is not set."""
    keys = [os.environ.get(f"AMAZON_{store}_{k}", "").strip() for k in KEY_NAMES]
    return AmazonLogin(*keys) if all(keys) else None


def warn_missing_amazon_keys(job: str, store: str) -> None:
    """Logs which settings a store needs before the job can read Amazon."""
    names = ", ".join(f"AMAZON_{store}_{k}" for k in KEY_NAMES)
    log.warning("%s %s skipped: set %s (the store's Amazon login)", job, store, names)


class WriteNotAllowedError(RuntimeError):
    """A gift call tried a write at Amazon other than a gift's quote, order or cancel."""


def is_gift_number(value: object) -> bool:
    """Whether this MCF order number is one of Flowmerce's gift orders."""
    return isinstance(value, str) and bool(GIFT_NUMBER.fullmatch(value))


def check_write(method: str, path: str, body: Mapping[str, Any]) -> None:
    """Refuse every write but the three a gift needs, before anything is sent."""
    if (method, path) == ("POST", MCF_PREVIEW):
        return
    if (method, path) == ("POST", MCF_ORDERS):
        numbers = (body.get("sellerFulfillmentOrderId"), body.get("displayableOrderId"))
        if all(is_gift_number(n) for n in numbers):
            return
    parts = path.removeprefix(f"{MCF_ORDERS}/").split("/")
    if method == "PUT" and path.startswith(f"{MCF_ORDERS}/") and len(parts) == 2:
        if is_gift_number(parts[0]) and parts[1] == "cancel":
            return
    raise WriteNotAllowedError(f"Flowmerce may not {method} {path} at Amazon for this order.")


class AmazonError(RuntimeError):
    """Amazon refused or never answered; status 0 means no answer at all."""

    def __init__(self, what: str, status: int, reason: str, code: str = "") -> None:
        super().__init__(f"{what}: Amazon {status or 'no answer'}: {reason[:REASON_CHARS]}")
        self.status = status
        self.reason = reason[:REASON_CHARS]
        self.code = code  # Amazon's own error code, e.g. InvalidInput: never holds an address

    def gone(self) -> bool:
        """Amazon has nothing for this order or parcel (too old, or never existed)."""
        return self.status in GONE


class SellingPartner:
    """One store's Amazon, call by call; counts the calls of one run."""

    def __init__(
        self,
        login: AmazonLogin,
        http: httpx.Client | None = None,
        *,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        timeout: float = TIMEOUT_SECONDS,
        tries: int = TRIES,
    ) -> None:
        self._login = login
        self._http = http or httpx.Client()
        self._sleep = sleep
        self._clock = clock
        self._timeout = timeout
        self._tries = tries
        self._last = -GAP_SECONDS
        self.calls = 0

    def get(self, what: str, path: str, query: dict[str, str] | None = None) -> dict[str, Any]:
        """One GET's JSON answer, keeping GAP_SECONDS after this store's previous call."""
        headers = self._ready()
        answer = self._send(what, "GET", SP_HOST + path, params=query or {}, headers=headers)
        return json_body(what, answer)

    def post(self, what: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
        """One POST's JSON answer (an empty dict when Amazon answers with no body). Asked again
        like `get`, so only for calls that are safe to repeat: an MCF preview, or an MCF create
        with a fixed order id (Amazon refuses the second copy as a duplicate)."""
        headers = {**self._ready(), "Content-Type": "application/json"}
        answer = self._send(what, "POST", SP_HOST + path, json=body, headers=headers)
        return json_body(what, answer)

    def quote(self, body: dict[str, Any]) -> dict[str, Any]:
        """What Amazon would charge for a gift and when it would arrive. Places nothing."""
        what = "Amazon gift quote"
        return json_body(what, self._write(what, "POST", MCF_PREVIEW, body, self._tries))

    def create_gift_order(self, body: dict[str, Any]) -> None:
        """Place a gift order: sent once, never repeated by itself."""
        self._write("Amazon gift order", "POST", MCF_ORDERS, body, tries=1)

    def cancel_gift_order(self, number: str) -> None:
        """Ask Amazon to stop a gift order (asking twice changes nothing)."""
        path = f"{MCF_ORDERS}/{number}/cancel"
        self._write("Amazon gift cancel", "PUT", path, {}, self._tries)

    def _write(
        self, what: str, method: str, path: str, body: dict[str, Any], tries: int
    ) -> httpx.Response:
        check_write(method, path, body)
        headers = self._ready()
        return self._send(what, method, SP_HOST + path, tries, json=body, headers=headers)

    def _ready(self) -> dict[str, str]:
        """Waits for this store's turn, counts the call and gives the headers it needs."""
        wait = self._last + GAP_SECONDS - self._clock()
        if wait > 0:
            self._sleep(wait)
        self._last = self._clock()
        token = self._token()
        self.calls += 1
        return {"x-amz-access-token": token, "Accept": "application/json"}

    def _token(self) -> str:
        """An access token, kept until TOKEN_SPARE_SECONDS before it runs out."""
        key = self._login.client_id + "|" + self._login.refresh_token[-12:]
        kept = _tokens.get(key)
        if kept and kept[1] > time.time():
            return kept[0]
        form = {
            "grant_type": "refresh_token",
            "refresh_token": self._login.refresh_token,
            "client_id": self._login.client_id,
            "client_secret": self._login.client_secret,
        }
        what = f"Amazon login (client id ...{self._login.client_id[-6:]})"
        body = json_body(what, self._send(what, "POST", LWA_URL, data=form))
        token = str(body.get("access_token") or "")
        if not token:
            raise AmazonError(what, 200, "no access token in the answer")
        life = max(60, int(body.get("expires_in") or TOKEN_LIFE_SECONDS) - TOKEN_SPARE_SECONDS)
        _tokens[key] = (token, time.time() + life)
        return token

    def _send(
        self, what: str, method: str, url: str, tries: int | None = None, **kw: Any
    ) -> httpx.Response:
        """One request, asked again on 429, 5xx or no answer; AmazonError when it gives up."""
        tries = tries or self._tries
        for attempt in range(1, tries + 1):
            last_try = attempt == tries
            try:
                answer = self._http.request(method, url, timeout=self._timeout, **kw)
            except httpx.TransportError as e:
                if last_try:
                    raise AmazonError(what, 0, str(e)) from e
                self._sleep(WAIT_SECONDS * attempt)
                continue
            if answer.status_code < 400:
                return answer
            if answer.status_code not in WORTH_ASKING_AGAIN or last_try:
                reason, code = amazon_reason(answer), amazon_code(answer)
                raise AmazonError(what, answer.status_code, reason, code)
            log.info("%s: Amazon %d, asking again", what, answer.status_code)
            self._sleep(wait_seconds(answer, attempt))
        raise AssertionError("unreachable: the last try returns or raises")


def json_body(what: str, answer: httpx.Response) -> dict[str, Any]:
    """A successful answer's JSON; AmazonError naming the call when it is not readable."""
    try:
        body = answer.json() if answer.content else {}
    except ValueError as e:
        raise AmazonError(what, answer.status_code, "the answer was not readable") from e
    return body if isinstance(body, dict) else {}


def wait_seconds(answer: httpx.Response, attempt: int) -> float:
    """Amazon's Retry-After when it gives one, else a little longer each try; never over a cap."""
    try:
        wait = float(answer.headers.get("Retry-After", ""))
    except ValueError:
        wait = 0.0
    if not wait > 0:  # missing, 0, negative or "nan": wait a little longer each try
        wait = WAIT_SECONDS * attempt
    return min(MAX_WAIT_SECONDS, wait)


def amazon_reason(answer: httpx.Response) -> str:
    """Amazon's own reason: the SP-API's errors list, or the login's error and description."""
    try:
        body = answer.json()
    except ValueError:
        return answer.text[:REASON_CHARS]
    if not isinstance(body, dict):
        return answer.text[:REASON_CHARS]
    errors = body.get("errors") or []
    if errors and isinstance(errors[0], dict):
        first = errors[0]
        return " - ".join(str(first.get(k)) for k in ("code", "message") if first.get(k))
    parts = [str(body.get(k)) for k in ("error", "error_description") if body.get(k)]
    return " - ".join(parts) or answer.text[:REASON_CHARS]


def amazon_code(answer: httpx.Response) -> str:
    """Amazon's error code alone (letters, digits, . and _), or '' when it gives none."""
    try:
        code = answer.json()["errors"][0]["code"]
    except ValueError, KeyError, IndexError, TypeError:
        return ""
    return code if isinstance(code, str) and re.fullmatch(r"[A-Za-z0-9_.]{1,60}", code) else ""

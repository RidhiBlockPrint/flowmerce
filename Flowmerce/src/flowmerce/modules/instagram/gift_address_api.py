"""The two public calls behind a creator's address link (owner, 22 Dec 2026; plan:
docs/plans/instagram-gift-go-live.md 4.4): check a link, and send an address. The only Instagram
routes without a person signed in. On the hosted copy only the frontend's own gate may call them
(seo/app.py, INTERNAL_PATHS); it passes the visitor's network address in `network`.

Errors: whatever is wrong with a link gives one and the same answer. An address field that is not
right is named. Anything else says only "try again in a few minutes"; the log gets the kind of
failure, never the request, because it holds an address.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Final

from fastapi import APIRouter, Body

from ..seo.auth import login_failed, login_throttle
from ..seo.util import HttpError
from . import gift_address, gift_hold, gifts
from .config import gift_address_link_on
from .service import InputError

log = logging.getLogger(__name__)

gift_address_public = APIRouter(prefix="/api/gift-address")

BAD_TRIES: Final = 10  # wrong links from one network address in 15 minutes
CLOSED: Final = (
    "This link no longer works. If you already sent your address, you are all set. If not, please "
    "message us on Instagram and we will send you a new link."
)
UNAVAILABLE: Final = "We could not save this right now. Please try again in a few minutes."
_bad_tries: dict[str, list[float]] = {}  # apart from sign-in's own count
_BODY: Any = Body(default={})


@gift_address_public.post("/check")
def check_link(body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Whether a link is open: the brand's name and what the form accepts, nothing else."""
    brand = _public(body, lambda: gift_address.brand_of_link(body.get("secret"), _now()))
    states = sorted(gifts.US_STATES)
    return {"brand": brand, "field_limits": gifts.FIELD_LIMITS, "states": states}


@gift_address_public.post("")
def send_address(body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Keep the creator's address (encrypted); the link then stops working."""
    _public(body, lambda: gift_address.receive(body.get("secret"), body.get("address"), _now()))
    return {"ok": True}


def _now() -> datetime:
    return datetime.now(UTC)


def _public[T](body: dict[str, Any], fn: Callable[[], T]) -> T:
    if not gift_address_link_on():
        raise _closed()
    tries = f"{str(body.get('network') or 'local')[:60]}"
    _not_too_many(tries)
    failure = ""
    try:
        gift_hold.check_key()
    except InputError:
        failure = "GIFT_ADDRESS_KEY is missing or not valid"
    if not failure:
        try:
            return fn()
        except gift_address.LinkClosedError:
            login_failed(tries, _bad_tries)
            raise _closed() from None
        except InputError as e:
            raise HttpError(400, str(e), "bad_request") from None
        except Exception as e:  # noqa: BLE001 - public boundary: nothing of the request may leak
            failure = type(e).__name__
    log.error("Instagram address link: a creator could not be served (%s).", failure)
    raise HttpError(503, UNAVAILABLE, "unavailable")


def _closed() -> HttpError:
    return HttpError(404, CLOSED, "link_closed")


def _not_too_many(tries: str) -> None:
    try:
        login_throttle(tries, BAD_TRIES, _bad_tries)
    except HttpError:
        text = "Too many tries. Please wait 15 minutes, then open your link again."
        raise HttpError(429, text, "throttled") from None

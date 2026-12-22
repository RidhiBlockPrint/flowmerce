"""Encrypting a creator's delivery address (owner, 22 Dec 2026, L2; plan:
docs/plans/instagram-gift-go-live.md 4.4): with its packing-slip note while a gift is being sent,
and as the creator sent it through their private link (gift_address.py, which stores it itself).

If Amazon's answer to a new order is lost, the identical order must be sent again, so both are kept
until Amazon has it: encrypted here with GIFT_ADDRESS_KEY (only in the server's .env), stored as
unreadable text in ig_gift_held, and deleted when Amazon has the order, on cancel, when the creator
is forgotten, or after HOLD_DAYS. One older than that is refused even if the clean-up has not run.

Errors: no key, a wrong key or an expired hold fail loudly to the sender; no message, log line or
exception here ever holds an address.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import gift_data as gdata
from .config import gift_address_key
from .gifts import HOLD_DAYS
from .service import InputError

_NO_KEY = (
    "Creators' addresses cannot be kept yet: GIFT_ADDRESS_KEY on the server is missing or not "
    "valid. Ask for it to be set (docs/development/setup.md)."
)


class UnreadableError(Exception):
    """Kept too long, or encrypted with another key."""


def check_key() -> None:
    """Refuse loudly, before anything is saved, when addresses could not be encrypted."""
    _box()


def keep(order_id: str, address: dict[str, str], note: str, now: datetime) -> None:
    """Hold the order's address and note, encrypted."""
    gdata.hold(order_id, seal({"address": address, "note": note}, now), now.isoformat())


def read(order_id: str, now: datetime) -> tuple[dict[str, str], str]:
    """The order's address and note, to send the identical order again."""
    secret = gdata.held(order_id)
    if secret is None:
        raise InputError("Its address is no longer kept. Cancel this gift and make a new one.")
    try:
        kept = unseal(secret, now)
    except UnreadableError:
        raise InputError(
            "Its address can no longer be read (too old, or the server's key changed). "
            "Cancel this gift and make a new one."
        ) from None
    return kept["address"], kept["note"]


def seal(kept: dict[str, Any], now: datetime) -> str:
    """This as unreadable text, stamped with the time it was kept."""
    return _box().encrypt_at_time(json.dumps(kept).encode(), int(now.timestamp())).decode()


def unseal(secret: str, now: datetime) -> dict[str, Any]:
    """What was sealed; UnreadableError after HOLD_DAYS or with another key."""
    longest = int(timedelta(days=HOLD_DAYS).total_seconds())
    try:
        text = _box().decrypt_at_time(secret.encode(), longest, int(now.timestamp()))
    except InvalidToken:
        raise UnreadableError from None
    kept: dict[str, Any] = json.loads(text)
    return kept


def _box() -> Fernet:
    try:
        return Fernet(gift_address_key())
    except ValueError:
        raise InputError(_NO_KEY) from None

"""The rules of Instagram > Gift orders, a gift to a creator through Amazon MCF (owner, 21 Dec 2026;
plan: docs/plans/instagram-gift-orders.md). TEST ONLY: nothing here talks to Amazon.

Pure functions, no reads: the order number, which rounds may get a gift, the items, the shipping
speed, the packing-slip note and the delivery address. The address and the note are checked the way
Amazon's model file (fulfillmentOutbound_2020-07-01) will check them, then thrown away by the
caller: never stored, logged or put in history. So every check here uses text rules only and every
failure is an InputError that names the field and never repeats what was typed (a failed number
conversion could carry the value into the crash handler's message).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any, Final

from .collabs import done
from .service import InputError

# Amazon's own limits (fulfillmentOutbound_2020-07-01): an order number of at most 40 characters,
# a packing-slip note (displayableOrderComment) of at most 750.
REF_LIMIT: Final = 40
NOTE_LIMIT: Final = 750
SPEEDS: Final = ("Standard", "Expedited", "Priority")
DEFAULT_SPEED: Final = "Standard"
# Owner, 21 Dec 2026 (G3, as recommended): up to 5 lines a gift and 3 of each size.
MAX_LINES: Final = 5
MAX_EACH: Final = 3
# A round that has ended gets no gift (plan 1.3, from the review): archived, Declined, No reply or
# Closed, or a creator marked "Do not work with" or forgotten.
ENDED_STAGES: Final = ("declined", "no_reply", "closed")
# Address lines: Amazon states no maximum; this keeps a typed line to a sensible length.
LINE_LIMIT: Final = 100
# ASCII digits only: Python's \d also takes other scripts' digits, which Amazon refuses.
ZIP: Final = re.compile(r"[0-9]{5}(-?[0-9]{4})?")
PHONE: Final = re.compile(r"[0-9+().\- ]{7,20}")
# USPS codes: states, DC, territories and military post offices (G6: United States only).
US_STATES: Final = frozenset(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC PR VI GU AS MP AA AE AP".split()
)
ADDRESS_FIELDS: Final = {
    "name": "Name",
    "line1": "Address line 1",
    "line2": "Address line 2",
    "city": "City",
    "state": "State",
    "zip": "ZIP code",
    "phone": "Phone",
}
REQUIRED_FIELDS: Final = ("name", "line1", "city", "state", "zip")


def order_ref(store_code: str, store_day: date, count: int) -> str:
    """The gift order's number: store code, GIFT, the store's date and that day's count, e.g.
    RBP-GIFT-20261221-01. Never a creator's name (it becomes Amazon's order id at go-live)."""
    ref = f"{store_code}-GIFT-{store_day:%Y%m%d}-{count:02d}"
    if len(ref) > REF_LIMIT:
        raise InputError(f"Too many gift orders today for {store_code}; try again tomorrow.")
    return ref


def ref_prefix(store_code: str, store_day: date) -> str:
    """The part of the number every gift order of that store and day shares."""
    return f"{store_code}-GIFT-{store_day:%Y%m%d}-"


def next_count(refs: list[str], prefix: str) -> int:
    """The next count after the day's numbers already made (1 for the first of the day)."""
    counts = [
        int(r[len(prefix) :]) for r in refs if r.startswith(prefix) and r[len(prefix) :].isdigit()
    ]
    return max(counts, default=0) + 1


def why_no_gift(collab: Mapping[str, Any]) -> str | None:
    """Why this round cannot get a gift, or None when it can. Earlier stages are fine: the team may
    skip stages."""
    creator = collab.get("creator") or {}
    if not collab.get("creator_id"):
        return "its creator was forgotten"
    if creator.get("do_not_work"):
        return "its creator is marked Do not work with"
    if collab.get("archived"):
        return "the round is archived"
    if collab.get("stage") in ENDED_STAGES or done(collab.get("stages") or {}, "closed"):
        return "the round has ended"
    return None


def speed(value: Any) -> str:
    """The shipping speed asked for, Standard when none is."""
    if value in (None, ""):
        return DEFAULT_SPEED
    if value not in SPEEDS:
        raise InputError(f"Choose a shipping speed: {', '.join(SPEEDS)}.")
    return str(value)


def check_note(value: Any) -> None:
    """The packing-slip note: required by Amazon, at most 750 characters."""
    if not isinstance(value, str) or not value.strip():
        raise InputError("Write the note for the packing slip.")
    if len(value) > NOTE_LIMIT:
        raise InputError(f"Keep the packing-slip note to {NOTE_LIMIT} characters.")


def check_address(value: Any) -> None:
    """A United States delivery address: name, line 1, city, state and ZIP code are required, line 2
    and phone are optional. Raises an InputError naming the first field that is not right."""
    if not isinstance(value, Mapping):
        raise InputError("Fill in the delivery address.")
    for key, label in ADDRESS_FIELDS.items():
        _check_line(value.get(key), label, required=key in REQUIRED_FIELDS)
    if str(value.get("country") or "US") != "US":
        raise InputError("Gifts go to addresses in the United States only.")
    if str(value["state"]).strip().upper() not in US_STATES:
        raise InputError("State: use the two-letter code, for example NY.")
    if not ZIP.fullmatch(str(value["zip"]).strip()):
        raise InputError("ZIP code: use 5 digits, or 9 as 12345-6789.")
    phone = str(value.get("phone") or "").strip()
    if phone and not PHONE.fullmatch(phone):
        raise InputError("Phone: use digits, spaces and + ( ) - only, 7 to 20 characters.")


def _check_line(value: Any, label: str, *, required: bool) -> None:
    if value in (None, ""):
        if required:
            raise InputError(f"{label}: fill this in.")
        return
    if not isinstance(value, str):
        raise InputError(f"{label}: type it as text.")
    if required and not value.strip():
        raise InputError(f"{label}: fill this in.")
    if len(value) > LINE_LIMIT:
        raise InputError(f"{label}: keep it to {LINE_LIMIT} characters.")


def items(asked: Any, choices: list[dict[str, Any]], who: str) -> list[dict[str, Any]]:
    """The order's lines from what the person picked, checked against the sizes and Amazon stock
    just read (`choices`, one per size and seller SKU). Each line names one seller SKU."""
    if not isinstance(asked, list) or not asked:
        raise InputError(f"{who}: choose at least one size.")
    if len(asked) > MAX_LINES:
        raise InputError(f"{who}: at most {MAX_LINES} sizes in one gift order.")
    by_key = {_key(c): c for c in choices if c.get("seller_sku")}
    lines, seen = [], set()
    for line in asked:
        if not isinstance(line, Mapping):
            raise InputError(f"{who}: choose the sizes again.")
        key = _key(line)
        choice = by_key.get(key)
        if choice is None:
            raise InputError(f"{who}: a size is not at Amazon or not in this round's prints.")
        if key in seen:
            raise InputError(
                f"{who}: {choice['size']} of {choice['product_title']} is chosen twice."
            )
        seen.add(key)
        lines.append(_line(choice, _quantity(line.get("quantity"), who), who))
    return lines


def _key(line: Mapping[str, Any]) -> tuple[str, str]:
    """A size and seller SKU as text, so whatever the page sent can be looked up."""
    return str(line.get("variant_id")), str(line.get("seller_sku"))


def _quantity(value: Any, who: str) -> int:
    allowed = {str(n): n for n in range(1, MAX_EACH + 1)}
    n = (
        allowed.get(str(value))
        if isinstance(value, (int, str)) and not isinstance(value, bool)
        else None
    )
    if n is None:
        raise InputError(f"{who}: choose a quantity of 1 to {MAX_EACH} for each size.")
    return n


def _line(choice: Mapping[str, Any], quantity: int, who: str) -> dict[str, Any]:
    if (choice.get("fulfillable") or 0) < quantity:
        raise InputError(
            f"{who}: Amazon has {choice.get('fulfillable') or 0} of {choice['size']} of "
            f"{choice['product_title']}; choose fewer or another size."
        )
    return {
        "product": choice["product_title"],
        "handle": choice["handle"],
        "variant_id": choice["variant_id"],
        "size": choice["size"],
        "seller_sku": choice["seller_sku"],
        "quantity": quantity,
    }

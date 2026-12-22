"""The rules of Instagram > Gift orders, a gift to a creator through Amazon MCF (owner, 21 Dec 2026;
plans: docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md).

Pure functions, no reads and no Amazon: the order number, which rounds may get a gift, the items
and what they are worth, the shipping speed, the packing-slip note, the delivery address, and the
state a person sees. The address and the note are never logged or put in history; a test order
drops them, a real one holds them encrypted until Amazon has it (gift_hold.py). So every check here
uses text rules only and every failure is an InputError that names the field and never repeats what
was typed (a failed number conversion could carry the value into the crash handler's message).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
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
# Address lines: Amazon's model states no maximum. These are the lengths the live operations app
# already sends to Amazon; a longer line is refused here by name, never cut short.
FIELD_LIMITS: Final = {
    "name": 50,
    "line1": 60,
    "line2": 60,
    "city": 50,
    "state": 2,
    "zip": 10,
    "phone": 20,
}
# An order Amazon did not answer for, and still does not know after this long, counts as Not sent.
UNCLEAR_MINUTES: Final = 30
# A held address and note are never kept longer (owner, 22 Dec 2026, L2). An order still unknown to
# Amazon by then will not turn up any more.
HOLD_DAYS: Final = 30
# The same, for one that can no longer be sent again: a day without it at Amazon is enough.
DROP_DAYS: Final = 1
# Amazon still stops an order in these states; from Processing on it is being packed.
CANCELLABLE: Final = ("NEW", "RECEIVED", "PLANNING")
NEVER_SHIPS: Final = ("UNFULFILLABLE", "INVALID", "COMPLETEPARTIALLED")
PARCEL_LOST: Final = ("UNDELIVERABLE", "RETURNING", "RETURNED", "LOST")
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
# States of a gift Amazon has under its number.
AT_AMAZON: Final = ("with_amazon", "problem")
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


def clean_note(value: Any) -> str:
    """The packing-slip note as Amazon gets it."""
    check_note(value)
    return _plain(value)


def check_note(value: Any) -> None:
    """The packing-slip note: required by Amazon, at most 750 characters."""
    if not isinstance(value, str) or not value.strip():
        raise InputError("Write the note for the packing slip.")
    if len(value) > NOTE_LIMIT:
        raise InputError(f"Keep the packing-slip note to {NOTE_LIMIT} characters.")


def clean_address(value: Any) -> dict[str, str]:
    """The delivery address checked and tidied, ready for Amazon: {name, line1, ...}."""
    check_address(value)
    tidy = {key: _plain(value.get(key) or "") for key in ADDRESS_FIELDS}
    return {**tidy, "state": tidy["state"].upper()}


def _plain(text: str) -> str:
    """Text without line breaks or other control characters, which Amazon refuses."""
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()


def check_address(value: Any) -> None:
    """A United States delivery address: name, line 1, city, state and ZIP code are required, line 2
    and phone are optional. Raises an InputError naming the first field that is not right."""
    if not isinstance(value, Mapping):
        raise InputError("Fill in the delivery address.")
    for key, label in ADDRESS_FIELDS.items():
        _check_line(value.get(key), label, FIELD_LIMITS[key], required=key in REQUIRED_FIELDS)
    if str(value.get("country") or "US") != "US":
        raise InputError("Gifts go to addresses in the United States only.")
    if str(value["state"]).strip().upper() not in US_STATES:
        raise InputError("State: use the two-letter code, for example NY.")
    if not ZIP.fullmatch(str(value["zip"]).strip()):
        raise InputError("ZIP code: use 5 digits, or 9 as 12345-6789.")
    phone = str(value.get("phone") or "").strip()
    if phone and not PHONE.fullmatch(phone):
        raise InputError("Phone: use digits, spaces and + ( ) - only, 7 to 20 characters.")


def _check_line(value: Any, label: str, limit: int, *, required: bool) -> None:
    if value in (None, ""):
        if required:
            raise InputError(f"{label}: fill this in.")
        return
    if not isinstance(value, str):
        raise InputError(f"{label}: type it as text.")
    if required and not value.strip():
        raise InputError(f"{label}: fill this in.")
    if len(value.strip()) > limit:
        raise InputError(f"{label}: keep it to {limit} characters.")
    if any("\ud800" <= ch <= "\udfff" for ch in value):  # half a character
        raise InputError(f"{label}: one of the characters did not arrive properly; type it again.")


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


# ------------------------------------------------------------------------------------ real orders
def short_of(lines: list[dict[str, Any]], stock: Mapping[str, int]) -> str | None:
    """Why Amazon's stock is too little for these lines, or None when there is enough. Two lines
    can name one seller SKU, so its quantities are added."""
    wanted: dict[str, int] = {}
    for line in lines:
        wanted[line["seller_sku"]] = wanted.get(line["seller_sku"], 0) + line["quantity"]
    for line in lines:
        held = stock.get(line["seller_sku"], 0)
        if held < wanted[line["seller_sku"]]:
            return f"Amazon now has {held} of {line['size']} of {line['product']}"
    return None


def priced(
    lines: list[dict[str, Any]],
    amazon: Mapping[str, tuple[int, str]],
    typed: Mapping[str, int],
    currency: str,
) -> list[dict[str, Any]]:
    """The lines with the price of one unit on Amazon now ({sku: (cents, currency)}); where Amazon
    gives none, the price the sender typed, marked so. Neither: price_cents stays empty."""
    out = []
    for line in lines:
        sku = line["seller_sku"]
        by_hand = sku not in amazon and sku in typed
        cents, money = amazon.get(sku) or (typed.get(sku), currency)
        out.append({**line, "price_cents": cents, "currency": money, "price_typed": by_hand})
    return out


def worth(order: Mapping[str, Any]) -> dict[str, int | None]:
    """What the gift is worth: its products at Amazon's price, and that plus Amazon's fee. Empty
    when a price or the fee is missing, or when they are not all in one currency."""
    lines = order.get("items") or []
    prices = [x.get("price_cents") for x in lines]
    money = {x.get("currency") for x in lines} | {order.get("currency")}
    if not lines or None in prices or len(money) != 1 or order.get("fee_cents") is None:
        return {"value_cents": None, "worth_cents": None}
    value = sum(int(x["price_cents"]) * int(x["quantity"]) for x in lines)
    return {"value_cents": value, "worth_cents": value + int(order["fee_cents"])}


def may_be_at_amazon(order: Mapping[str, Any]) -> bool:
    """Whether Amazon may have the order although it is not confirmed: then only the identical
    order may be sent again, and it cannot simply be dropped."""
    return order.get("state") in ("checking", "not_sent") and bool(order.get("posted_at"))


def on_its_way(order: Mapping[str, Any]) -> bool:
    """Whether this gift reached, or may still reach, the creator."""
    sent = ("checking", "with_amazon", "problem", "cancelling")
    return order.get("state") in sent or may_be_at_amazon(order)


def waited(since: Any, now: datetime, span: timedelta) -> bool:
    """Whether at least `span` has passed since that stored moment."""
    return now - datetime.fromisoformat(str(since)) >= span


def same_items(lines: list[dict[str, Any]], at_amazon: Mapping[str, int]) -> bool:
    """Whether the order Amazon holds under this number has exactly these seller SKUs."""
    ours: dict[str, int] = {}
    for line in lines:
        ours[line["seller_sku"]] = ours.get(line["seller_sku"], 0) + int(line["quantity"])
    return ours == dict(at_amazon)


def shown_state(order: Mapping[str, Any], parcels: list[dict[str, Any]]) -> str:
    """The state a person sees: a gift with Amazon moves on by itself with Amazon's own figures."""
    if order["state"] != "with_amazon" or not parcels:
        return str(order["state"])
    status = str(parcels[0].get("order_status") or "").upper()
    if status == "CANCELLED":
        return "cancelled"
    if status in NEVER_SHIPS or any(_tracking(p) in PARCEL_LOST for p in parcels):
        return "problem"
    if all(_arrived(p) for p in parcels) and status == "COMPLETE":
        return "delivered"
    return "shipped" if any(has_left(p) for p in parcels) else "with_amazon"


def has_left(parcel: Mapping[str, Any]) -> bool:
    """Whether Amazon has sent this parcel, also before it gives a tracking number."""
    return bool(parcel.get("shipped_at") or parcel.get("tracking_number") or _arrived(parcel))


def _tracking(parcel: Mapping[str, Any]) -> str:
    return str(parcel.get("tracking_status") or "").upper()


def _arrived(parcel: Mapping[str, Any]) -> bool:
    return bool(parcel.get("delivered_at")) or _tracking(parcel) == "DELIVERED"

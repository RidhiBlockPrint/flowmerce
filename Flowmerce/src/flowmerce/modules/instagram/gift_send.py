"""Sending a gift to a creator through Amazon MCF, for real (owner, 22 Dec 2026; plan:
docs/plans/instagram-gift-go-live.md, part 1): stock and speeds from Amazon, one send, cancelling,
and settling what Amazon left unclear. Behind INSTAGRAM_GIFT_AMAZON (asking) and
INSTAGRAM_GIFT_SEND (placing).

A gift is never sent twice (4.2). The order has one number, unique here and at Amazon. A send first
claims the order in one database step (`checking`), so two clicks or two people give one send. Just
before the order leaves, `posted_at` is stored; from then on, until Amazon clearly refuses, Amazon
may have it: it can only be sent again unchanged, under the same number, and is dropped only once
Amazon confirms the cancel, or when Amazon still does not have it after 30 days (1 day when it can
no longer be sent again). The 5-minute check (gift_jobs.py) settles what stays open, asks again
for an unanswered cancel, and finds an order that arrived late. A second gift for a round goes only
when the sender was shown the first.

Errors. Loud to the person: every send or cancel that did not go through, with what to do next.
Quiet with a log line: Amazon's stock while choosing sizes (the stored figure is shown), the round's
history line and Gift sent date (the answer says so). Never undoes a sent gift: when Amazon has the
order and our save fails, the answer says so and the 5-minute check repairs the record. The log
names the order number, the store and Amazon's status only, because Amazon's text can repeat the
address.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..shipping.supabase import SupabaseError
from ..sync.amazon_sp import AmazonError, SellingPartner
from . import (
    collab_service,
    collabs,
    data,
    gift_address,
    gift_amazon,
    gift_hold,
    gift_links,
    gifts,
    service,
)
from . import creator_data as cdata
from . import creator_frame as cf
from . import gift_data as gdata
from . import gift_result_data as rdata
from . import gift_service as gs
from .config import gift_send_on
from .service import InputError

log = logging.getLogger(__name__)

OPEN_STATES: Final = ("checking", "cancelling")
AT_AMAZON: Final = gifts.AT_AMAZON
ROUND_TRIES: Final = 3
# How long after Amazon took a gift the check still fills a round date a restart left out.
REPAIR_HOURS: Final = 24
CHECKING_TEXT: Final = (
    "Amazon did not answer clearly, so Flowmerce is checking with Amazon. Do not send this gift "
    "again from anywhere; the list shows the result within 30 minutes."
)
SAVED_LATE_TEXT: Final = (
    "The gift IS with Amazon, but Flowmerce could not save that yet. Do not send it again; the "
    "list catches up within 5 minutes."
)


@dataclass(frozen=True)
class _Agreed:
    """What the sender typed and saw in the last check."""

    address: dict[str, str]
    note: str
    shown_fee: int
    typed: Mapping[str, int]
    seen: list[str]


# ------------------------------------------------------------------------------- before sending
def stock_for_round(collab_id: str) -> dict[str, Any]:
    """Amazon's stock now for the sizes of a round's prints. When Amazon cannot be asked the form
    keeps the stored figures with their time: `stock` is None and `why` says so."""
    collab = gs.round_for_gift(collab_id)
    skus = [str(c["seller_sku"]) for c in gs.choices_of(collab) if c.get("seller_sku")]
    try:
        stock = gift_amazon.stock_now(_amazon(collab["store_id"]), skus)
    except InputError as e:
        return {"stock": None, "why": str(e)}
    except AmazonError as e:
        log.warning("Instagram gifts: Amazon's stock was not read (%s).", e.status or "no answer")
        return {"stock": None, "why": gift_amazon.in_words(e)}
    return {"stock": {s: stock.get(s, 0) for s in skus}, "why": None}


def speeds_for_gift(body: dict[str, Any]) -> dict[str, Any]:
    """Compare speeds: Amazon's fee and arrival dates per speed for these sizes to this address,
    and today's price of each. Nothing is stored and nothing is placed."""
    collab = gs.round_for_gift(body.get("collab_id"))
    address = gifts.clean_address(body.get("address"))
    lines = _lines(body, collab)
    amazon = _amazon(collab["store_id"])
    try:
        found = gift_amazon.quotes(amazon, address, lines)
        prices = gift_amazon.prices_now(amazon, _skus(lines))
    except AmazonError as e:
        raise InputError(f"{gs.who(collab)}: {gift_amazon.in_words(e)}") from None
    return {
        "speeds": [{"speed": s, **q} for s, q in found.items()],
        "prices": {sku: {"price_cents": c, "currency": m} for sku, (c, m) in prices.items()},
    }


# -------------------------------------------------------------------------------------- sending
def send_gift(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Send a gift the person has just checked. The order's id comes from the page, so the same
    click twice, or a correction after Not sent, stays one order with one number."""
    _sending_allowed()
    order_id = service._id(body.get("id"), "gift order")
    same = gdata.gift_order(order_id)
    if same is not None and not _can_correct(same):
        return _answer(same, _already_text(same))
    collab = gs.round_for_gift(body.get("collab_id"))
    if same is not None and same["collab_id"] != collab["id"]:
        raise InputError(f"{same['order_ref']} belongs to another gift round; reload the page.")
    address = gifts.clean_address(body.get("address"))
    note = gifts.clean_note(body.get("note"))
    agreed = _agreed(body, (address, note), _typed_prices(body))
    wanted = {"items": _lines(body, collab), "speed": gifts.speed(body.get("speed"))}
    amazon = _amazon(collab["store_id"])
    gift_links.keep_answer_before_sending(collab, body, by)
    order, claimed = _claim(same, order_id, collab, wanted, by, now)
    if not claimed:
        return _answer(order, _already_text(order))
    return _send(order, amazon, agreed, by, now)


def send_again(order_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Send the identical order again after Amazon left it unclear: same number, items, address,
    note and speed, so even a first order that arrives late cannot become a second parcel."""
    _sending_allowed()
    order = _live_order(order_id)
    if order["state"] != "not_sent" or not gifts.may_be_at_amazon(order):
        raise InputError(f"{order['order_ref']}: there is nothing to send again; reload the page.")
    gs.round_for_gift(order["collab_id"])
    kept_prices = {x["seller_sku"]: x["price_cents"] for x in order["items"]}
    agreed = _agreed(body, gift_hold.read(order["id"], now), kept_prices)
    amazon = _amazon(order["store_id"])
    claim = {"state": "checking", "claimed_at": now.isoformat(), "sent_by": by, "reason": None}
    claimed = _claim_version(order, body, claim)
    found = _look_up(amazon, claimed)
    if isinstance(found, dict):
        return _settle_found(claimed, found, by, now)
    if isinstance(found, AmazonError):
        return _not_sent(claimed, "Amazon could not be asked", gift_amazon.in_words(found))
    return _send(claimed, amazon, agreed, by, now)


def _send(
    order: dict[str, Any], amazon: SellingPartner, agreed: _Agreed, by: str, now: datetime
) -> dict[str, Any]:
    """From a claimed order to Amazon: look for other gifts of the round, hold the address, ask
    stock, fee and price again, save the costs with posted_at, and place the order once."""
    try:
        unseen = _unseen_gifts(order, agreed.seen)
    except SupabaseError:
        _not_sent(order, "The round's other gifts could not be read", "")
        raise
    if unseen:
        return _not_sent_beside(order, unseen)
    first_time = not order.get("posted_at")
    if first_time:
        try:
            gift_hold.keep(order["id"], agreed.address, agreed.note, now)
        except SupabaseError:
            _not_sent(order, "Flowmerce could not keep the address", "")
            raise
    checked = _asked(lambda: _last_checks(order, amazon, agreed))
    if isinstance(checked, AmazonError):
        _log_refusal("check before sending", order, checked)
        return _not_sent(order, _stored_reason(checked), gift_amazon.in_words(checked))
    costs, stop = checked
    if stop:
        return _not_sent({**order, **costs}, *stop, values=costs)
    posted = gdata.claim_gift(order, {**costs, "posted_at": now.isoformat()})
    if posted is None:
        fresh = _live_order(order["id"])
        return _answer(fresh, _already_text(fresh))
    refusal = _asked(lambda: gift_amazon.place(amazon, posted, agreed.address, agreed.note))
    if refusal is None:
        return _accept(posted, by, now)
    _log_refusal("send", posted, refusal)
    return _after_no(posted, amazon, refusal, first_time, by, now)


def _unseen_gifts(order: Mapping[str, Any], seen: list[str]) -> list[str]:
    """Other gifts going to the round that the sender was not shown. Asked after the claim, so of
    two people sending at the same moment at least one is stopped (perhaps both), never none."""
    rest = gdata.live_orders_of_rounds([order["collab_id"]])
    others = [o["order_ref"] for o in rest if o["id"] != order["id"] and gifts.on_its_way(o)]
    return [ref for ref in others if ref not in seen]


def _not_sent_beside(order: dict[str, Any], others: list[str]) -> dict[str, Any]:
    names = ", ".join(others)
    text = f"This round already has a gift: {names}. Send another only if you mean to."
    out = _not_sent(order, f"The round already has {names}"[:300], text)
    return {**out, "other_gifts": others}


def _last_checks(
    order: dict[str, Any], amazon: SellingPartner, agreed: _Agreed
) -> tuple[dict[str, Any], tuple[str, str] | None]:
    """The costs to save, and why not to send (what is stored, what the sender reads) or None."""
    lines = order["items"]
    short = gifts.short_of(lines, gift_amazon.stock_now(amazon, _skus(lines)))
    if short:
        return {}, (short, f"{short}. Choose fewer or another size.")
    offer = gift_amazon.quotes(amazon, agreed.address, lines)[order["speed"]]
    if not offer["ok"]:
        return {}, (offer["why"], f"{offer['why']}. Choose another speed or size.")
    priced = gifts.priced(
        lines, gift_amazon.prices_now(amazon, _skus(lines)), agreed.typed, offer["currency"]
    )
    costs = {k: offer[k] for k in ("fee_cents", "currency", "arrive_from", "arrive_by")}
    costs["items"] = priced
    missing = next((x for x in priced if not x["price_cents"]), None)
    if missing:
        what = f"{missing['size']} of {missing['product']}"
        return {**costs, "items": lines}, (
            f"Amazon gave no price for {what}",
            f"Amazon gave no price for {what}. Type its price, then send.",
        )
    if offer["fee_cents"] > agreed.shown_fee:
        now_costs = f"{offer['fee_cents'] / 100:.2f} {offer['currency']}"
        return costs, (
            "Amazon's fee went up since it was shown",
            f"Amazon's fee is now {now_costs}, more than was shown. Check it, then send.",
        )
    return costs, None


def _after_no(
    order: dict[str, Any],
    amazon: SellingPartner,
    e: AmazonError,
    first_time: bool,
    by: str,
    now: datetime,
) -> dict[str, Any]:
    """Placing failed. The number is looked up: found means placed (a lost answer, or "already
    exists"). Not found after a clear refusal means Not sent; anything else stays Checking."""
    found = _look_up(amazon, order)
    if isinstance(found, dict):
        return _settle_found(order, found, by, now)
    unclear = e.status == 0 or e.status >= 500 or isinstance(found, AmazonError)
    if unclear:
        return _answer(order, CHECKING_TEXT)
    text = gift_amazon.in_words(e)
    if not first_time:  # the earlier, unanswered send may still arrive: it stays locked
        return _not_sent(order, _stored_reason(e), text)
    return _not_sent(order, _stored_reason(e), text, values={"posted_at": None})


def _look_up(
    amazon: SellingPartner, order: Mapping[str, Any]
) -> dict[str, Any] | AmazonError | None:
    """The order at Amazon, None when Amazon does not have it, or the error when it cannot say."""
    found = _asked(lambda: gift_amazon.find(amazon, order["order_ref"]))
    if isinstance(found, AmazonError):
        _log_refusal("lookup", order, found)
    return found


def _asked[T](ask: Callable[[], T]) -> T | AmazonError:
    """What Amazon answered, or its error as a value: handled outside `except`, so an unexpected
    failure later can never print Amazon's text (it can repeat the address) in its traceback."""
    try:
        return ask()
    except AmazonError as e:
        return e


def _settle_found(
    order: dict[str, Any], found: Mapping[str, Any], by: str, now: datetime
) -> dict[str, Any]:
    """Amazon has this number. The same sizes: the gift is placed, unless Amazon has cancelled it.
    Other sizes, or an order Amazon cannot fill: a person has to look."""
    if not gifts.same_items(order["items"], found["items"]):
        return _problem(order, "Amazon holds other items under this number")
    if found["status"] == "CANCELLED":
        return _finish_cancel(_claim_now(order, _cancelled(by, now)), by)
    if found["status"] in gifts.NEVER_SHIPS:
        return _problem(order, "Amazon has the order but cannot ship all of it")
    return _accept(order, by, now)


def _problem(order: dict[str, Any], what: str) -> dict[str, Any]:
    reason = f"{what}: look at it in Seller Central"
    saved = gdata.claim_gift(order, {"state": "problem", "reason": reason})
    _forget_address(order)
    _forget_received(order)
    return _answer(saved or _live_order(order["id"]), f"{reason}.")


def _accept(order: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Amazon has the gift: the state, the held address deleted, the round's Gift sent date and
    history line. Whoever settles the order first does this once."""
    values = {"state": "with_amazon", "accepted_at": now.isoformat(), "reason": None}
    try:
        saved = gdata.claim_gift(order, values)
    except SupabaseError as e:
        log.error(
            "Instagram gift %s is with Amazon but not saved (%s).", order["order_ref"], e.state
        )
        return _answer(order, SAVED_LATE_TEXT)
    if saved is None:
        fresh = _live_order(order["id"])
        return _answer(fresh, _already_text(fresh))
    _forget_address(saved)
    _forget_received(saved)
    dated = _date_round(saved, by)
    gs.history(saved, {"gift_order": saved["order_ref"], "sent": True}, by)
    text = f"{saved['order_ref']} is with Amazon. Amazon will pack and ship it."
    if dated is None:
        text += " The round's Gift sent date was not filled: type it on the round."
    return _answer(saved, text, sent=True)


def _not_sent(
    order: dict[str, Any], reason: str, text: str, values: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The gift did not go. The address stays held only while Amazon may still have the order."""
    values = {**(values or {}), "state": "not_sent", "reason": reason[:300]}
    saved = gdata.claim_gift(order, values)
    if saved is not None and not gifts.may_be_at_amazon(saved):
        _forget_address(saved)
    fresh = saved or _live_order(order["id"])
    return _answer(fresh, f"{order['order_ref']} was not sent. {text}".strip())


# ----------------------------------------------------------------------------------- cancelling
def cancel(order_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Cancel a gift order. A real one: here when Amazon never had it, otherwise at Amazon while
    Amazon still allows it."""
    order = gdata.gift_order(service._id(order_id, "gift order"))
    if order is None or order["mode"] != "live":
        return gs.cancel_gift_order(order_id, body, by)
    order = _live_order(order_id)
    if order["state"] in ("cancelled", "cancelling"):
        return _answer(order, "")
    if order["state"] == "checking":
        raise InputError(f"{order['order_ref']}: Flowmerce is still checking with Amazon; wait.")
    if service._version(body) != order["version"]:
        raise cf.conflict(order["order_ref"], order)
    if _can_correct(order):
        return _finish_cancel(_claim_now(order, _cancelled(by, now)), by)
    return _cancel_with_amazon(order, by, now)


def _cancel_with_amazon(order: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    ref = order["order_ref"]
    amazon = _amazon(order["store_id"])
    found = _look_up(amazon, order)
    if isinstance(found, AmazonError):
        raise InputError(f"{ref}: {gift_amazon.in_words(found)}")
    if found is None:
        return _cancel_unknown(order, by, now)
    if found["status"] == "CANCELLED":
        return _finish_cancel(_claim_now(order, _cancelled(by, now)), by)
    if order["state"] == "not_sent":  # it arrived late: first record that Amazon has it
        _settle_found(order, found, by, now)
        order = _live_order(order["id"])
        if order["state"] != "with_amazon":
            return _answer(order, f"{ref}: {order.get('reason') or 'it changed; reload the page'}.")
    if found["status"] not in gifts.CANCELLABLE:
        raise InputError(f"{ref}: too late, Amazon is already packing or shipped it.")
    asked = _claim_now(order, {"state": "cancelling", "cancelled_by": by})
    return _cancel_at_amazon(asked, order["state"], amazon, by, now)


def _cancel_unknown(order: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Amazon does not have the number. An unanswered send may still arrive, so it is dropped only
    after HOLD_DAYS, or after DROP_DAYS when it can no longer be sent again (its address is gone or
    unreadable, or the round has ended)."""
    again = _can_send_again(order, now)
    span = timedelta(days=gifts.HOLD_DAYS if again else gifts.DROP_DAYS)
    if order["state"] == "not_sent" and gifts.waited(order["posted_at"], now, span):
        return _finish_cancel(_claim_now(order, _cancelled(by, now)), by)
    then = "Press Send again, then cancel it." if again else "Cancel it again tomorrow."
    raise InputError(
        f"{order['order_ref']}: Amazon does not have this order yet, but it may still arrive. "
        f"{then}"
    )


def _can_send_again(order: Mapping[str, Any], now: datetime) -> bool:
    try:
        gs.round_for_gift(order["collab_id"])
        gift_hold.read(order["id"], now)
    except InputError:
        return False
    return True


def _cancel_at_amazon(
    order: dict[str, Any], state_before: str, amazon: SellingPartner, by: str, now: datetime
) -> dict[str, Any]:
    """Ask Amazon to cancel, then look: a refusal can also mean an earlier try already worked.
    Unanswered, the order stays Cancelling and the 5-minute check asks again."""
    ref = order["order_ref"]
    refusal = _asked(lambda: amazon.cancel_gift_order(ref))
    if refusal:
        _log_refusal("cancel", order, refusal)
    found = _look_up(amazon, order)
    if isinstance(found, dict) and found["status"] == "CANCELLED":
        done = gdata.claim_gift(order, _cancelled(by, now))
        return _finish_cancel(done, by) if done else _answer(_live_order(order["id"]), "")
    if refusal and _is_no(refusal) and isinstance(found, dict):
        reason = f"Not cancelled: {_stored_reason(refusal)}"
        gdata.claim_gift(order, {"state": state_before, "cancelled_by": None, "reason": reason})
        raise InputError(f"{ref} was not cancelled. {gift_amazon.in_words(refusal)}")
    return _answer(order, f"{ref}: Amazon was asked to cancel; waiting for its yes.")


def _is_no(e: AmazonError) -> bool:
    """A clear no from Amazon; busy (429, 5xx) or silent is not one."""
    return 400 <= e.status < 500 and e.status != 429


def _cancelled(by: str | None, now: datetime) -> dict[str, Any]:
    return {"state": "cancelled", "cancelled_by": by, "cancelled_at": now.isoformat()}


def _finish_cancel(order: dict[str, Any], by: str) -> dict[str, Any]:
    _forget_address(order)
    dated = _undate_round(order, by)
    gs.history(order, {"gift_order": order["order_ref"], "live": True, "cancelled": True}, by)
    text = f"{order['order_ref']} is cancelled."
    if not dated:
        text += " Check the round's Gift sent date: it could not be changed."
    return _answer(order, text)


# ----------------------------------------------------------------------------- the round's date
def _date_round(order: dict[str, Any], by: str) -> bool | None:
    """Fill the round's Gift sent with the store's date of sending, when it has none. True: filled;
    False: it had one; None: could not be saved."""
    day = _sent_day(order)

    def fill(stages: dict[str, Any]) -> dict[str, Any] | None:
        return None if collabs.gift_sent_on(stages) else {**stages, "gift_sent": {"on": day}}

    changed = _change_stages(order, fill, by)
    if changed:
        _remember_filled(order, day)
    return changed


def _undate_round(order: dict[str, Any], by: str) -> bool:
    """After a cancel: take back the Gift sent date only when Flowmerce filled it for this gift and
    nobody changed it. Another gift still going to the round gives its own date."""
    filled = order.get("filled_sent_on")
    if not filled:
        return True
    try:
        rest = gdata.live_orders_of_rounds([order["collab_id"]])
    except SupabaseError as e:
        log.warning("Instagram gift %s: round date not checked (%s).", order["order_ref"], e.state)
        return False
    other = next((o for o in rest if o["state"] in AT_AMAZON and o["id"] != order["id"]), None)

    def take_back(stages: dict[str, Any]) -> dict[str, Any] | None:
        if str(collabs.gift_sent_on(stages)) != str(filled):
            return None
        kept = {k: v for k, v in stages.items() if k != "gift_sent"}
        return {**kept, "gift_sent": {"on": _sent_day(other)}} if other else kept

    changed = _change_stages(order, take_back, by)
    if changed and other:
        _remember_filled(other, _sent_day(other))
    return changed is not None


def _change_stages(order: dict[str, Any], change: Any, by: str) -> bool | None:
    """Save the round's stages as `change` gives them, trying again when someone saved the round
    meanwhile. True: changed; False: nothing to change; None: could not be saved (logged)."""
    try:
        for _ in range(ROUND_TRIES):
            r = cdata.collab(order["collab_id"])
            stages = change(dict(r.get("stages") or {})) if r else None
            if r is None or stages is None:
                return False
            values = {**collab_service._stage_fields(stages), "updated_by": by}
            values["updated_at"] = data.now_iso()
            if cdata.claim_collab(r["id"], r["version"], values):
                return True
    except SupabaseError as e:
        log.warning("Instagram gift %s: round date not saved (%s).", order["order_ref"], e.state)
        return None
    log.warning("Instagram gift %s: the round kept changing; date not saved.", order["order_ref"])
    return None


def _remember_filled(order: dict[str, Any], day: str) -> None:
    try:
        gdata.claim_gift(order, {"filled_sent_on": day})
    except SupabaseError as e:
        log.warning("Instagram gift %s: filled date not noted (%s).", order["order_ref"], e.state)


def _sent_day(order: Mapping[str, Any]) -> str:
    zone = ZoneInfo(service._store_by_id(order["store_id"])["timezone"])
    return datetime.fromisoformat(str(order["posted_at"])).astimezone(zone).date().isoformat()


# ------------------------------------------------------------------- settling, Forget, clean-up
def settle_open(now: datetime) -> int:
    """The 5-minute check: ask Amazon about every gift still Checking or Cancelling and every Not
    sent one it may yet receive, and finish the round of one just accepted when a restart came in
    between; how many were looked at. One that fails is logged and the others go on."""
    late_since = (now - timedelta(days=gifts.HOLD_DAYS)).isoformat()
    orders = gdata.orders_in(OPEN_STATES) + gdata.unclear_since(late_since)
    for order in orders:
        _guarded(_settle, order, now)
    undated = gdata.undated_since((now - timedelta(hours=REPAIR_HOURS)).isoformat())
    for order in undated:
        _guarded(_finish_round, order, now)
    return len(orders) + len(undated)


def _guarded(
    step: Callable[[dict[str, Any], datetime], None], order: dict[str, Any], now: datetime
) -> None:
    try:
        step(order, now)
    except (AmazonError, InputError, SupabaseError) as e:
        why = getattr(e, "state", None) or getattr(e, "status", None) or type(e).__name__
        log.warning("Instagram gift %s: not settled yet (%s).", order["order_ref"], why)


def _finish_round(order: dict[str, Any], now: datetime) -> None:
    """The Gift sent date and history line of a gift accepted just before a restart."""
    by = str(order.get("sent_by") or order.get("created_by") or "")
    if _date_round(order, by):
        gs.history(order, {"gift_order": order["order_ref"], "sent": True}, by)


def _settle(order: dict[str, Any], now: datetime) -> None:
    by = str(order.get("sent_by") or order.get("created_by") or "")
    long_enough = timedelta(minutes=gifts.UNCLEAR_MINUTES)
    if order["state"] == "checking" and not order.get("posted_at"):
        if gifts.waited(order["claimed_at"], now, long_enough):
            _not_sent(order, "Flowmerce stopped before it was sent", "")
        return
    amazon = _amazon(order["store_id"])
    found = gift_amazon.find(amazon, order["order_ref"])
    if order["state"] == "cancelling":
        _settle_cancel(order, found, amazon, now)
    elif found is not None:
        _settle_found(order, found, by, now)
    elif order["state"] == "checking" and gifts.waited(order["claimed_at"], now, long_enough):
        _not_sent(order, "Amazon does not have it", "")


def _settle_cancel(
    order: dict[str, Any], found: dict[str, Any] | None, amazon: SellingPartner, now: datetime
) -> None:
    by = str(order.get("cancelled_by") or "")
    if found is None:
        return
    if found["status"] == "CANCELLED":
        done = gdata.claim_gift(order, _cancelled(by, now))
        if done:
            _finish_cancel(done, by)
        return
    if found["status"] in gifts.CANCELLABLE:  # the first request may never have reached Amazon
        _cancel_at_amazon(order, "with_amazon", amazon, by, now)
        return
    late = "Too late to cancel: Amazon had already packed it"
    gdata.claim_gift(order, {"state": "with_amazon", "reason": late, "cancelled_by": None})


def clean_held(now: datetime) -> int:
    """Delete held addresses past HOLD_DAYS, and any left behind by a gift that no longer needs
    one; how many. Needs no Amazon and no switch."""
    gone = gdata.drop_held_before((now - timedelta(days=gifts.HOLD_DAYS)).isoformat())
    done = [i for i in gdata.held_orders() if not _still_needed(gdata.gift_order(i))]
    gdata.drop_held(done)
    return gone + len(done)


def _still_needed(order: Mapping[str, Any] | None) -> bool:
    return order is not None and order["state"] in ("checking", "not_sent")


def before_forget(collab_ids: list[str], handle: str) -> None:
    """Forget a creator: refused while Amazon may still hold an unconfirmed gift of theirs; then
    every address held for or received from them is deleted. Without the gift tables there is
    nothing to do."""
    try:
        orders = gdata.live_orders_of_rounds(collab_ids)
        waiting = [o for o in orders if o["state"] in OPEN_STATES or gifts.may_be_at_amazon(o)]
        if waiting:
            raise InputError(
                f"@{handle}: {waiting[0]['order_ref']} is not settled with Amazon yet. Wait, or "
                "send it again and cancel it, then Forget."
            )
        gdata.drop_held([o["id"] for o in orders])
    except SupabaseError as e:
        if not gdata.not_set_up(e):
            raise
        orders = []
    rdata.forget([o["id"] for o in orders], handle)
    gift_address.forget(collab_ids)


# -------------------------------------------------------------------------------------- helpers
def _sending_allowed() -> None:
    if not gift_send_on():
        raise InputError("Sending gifts to Amazon is switched off (INSTAGRAM_GIFT_SEND).")
    gift_hold.check_key()


def _amazon(store_id: str) -> SellingPartner:
    return gift_amazon.store_amazon(str(service._store_by_id(store_id)["code"]))


def _lines(body: dict[str, Any], collab: dict[str, Any]) -> list[dict[str, Any]]:
    """The sizes asked for, checked against the round's prints. Stock is not checked here: Amazon
    is asked for today's figure instead of the stored one."""
    in_stock = [{**c, "fulfillable": gifts.MAX_EACH} for c in gs.choices_of(collab)]
    return gifts.items(body.get("items"), in_stock, gs.who(collab))


def _skus(lines: list[dict[str, Any]]) -> list[str]:
    return [str(x["seller_sku"]) for x in lines]


def _agreed(
    body: Mapping[str, Any], held: tuple[dict[str, str], str], typed: Mapping[str, int]
) -> _Agreed:
    return _Agreed(*held, shown_fee=_shown_fee(body), typed=typed, seen=_seen_gifts(body))


def _seen_gifts(body: Mapping[str, Any]) -> list[str]:
    """The round's other gifts the last check named; without the list, none was seen."""
    seen = body.get("seen_gifts") or []
    return [str(ref) for ref in seen] if isinstance(seen, list) else []


def _shown_fee(body: Mapping[str, Any]) -> int:
    """The fee the person saw and agreed to, in cents: no fee seen, no send (L4)."""
    fee = body.get("shown_fee_cents")
    if not isinstance(fee, int) or isinstance(fee, bool) or fee < 0:
        raise InputError("Press Compare speeds first, so you see Amazon's fee before sending.")
    return fee


def _typed_prices(body: Mapping[str, Any]) -> dict[str, int]:
    """Prices typed for sizes Amazon gives none for: {seller_sku: cents}, never 0."""
    typed = body.get("typed_prices") or {}
    if not isinstance(typed, Mapping):
        raise InputError("Type each price as an amount, like 24.50.")
    cents = {str(sku): collab_service._amount_cents(v) for sku, v in typed.items()}
    return {sku: c for sku, c in cents.items() if c}


def _can_correct(order: Mapping[str, Any]) -> bool:
    """Not sent, and Amazon certainly does not have it: it may be changed and sent."""
    return order["state"] == "not_sent" and not gifts.may_be_at_amazon(order)


def _claim(
    same: dict[str, Any] | None,
    order_id: str,
    collab: dict[str, Any],
    wanted: dict[str, Any],
    by: str,
    now: datetime,
) -> tuple[dict[str, Any], bool]:
    """The one step that lets one person send: a new order saved as Checking, or a Not sent one
    taken. False with the stored order when someone else was first."""
    claim = {
        **wanted,
        "state": "checking",
        "sent_by": by,
        "claimed_at": now.isoformat(),
        "reason": None,
    }
    if same is not None:
        taken = gdata.claim_gift(same, claim)
        return (taken, True) if taken else (_live_order(order_id), False)
    row = {
        **claim,
        "id": order_id,
        "workspace_id": collab["workspace_id"],
        "store_id": collab["store_id"],
        "collab_id": collab["id"],
        "mode": "live",
        "checked": True,
        "created_by": by,
    }
    return gs.insert_numbered(row, gs.store_day(collab["store_id"], now))


def _claim_version(
    order: dict[str, Any], body: dict[str, Any], values: dict[str, Any]
) -> dict[str, Any]:
    """Change the order the person was looking at; refused when it changed meanwhile."""
    return _claim_now({**order, "version": service._version(body)}, values)


def _claim_now(order: dict[str, Any], values: dict[str, Any]) -> dict[str, Any]:
    saved = gdata.claim_gift(order, values)
    if saved is None:
        raise cf.conflict(order["order_ref"], gdata.gift_order(order["id"]) or order)
    return saved


def _live_order(order_id: Any) -> dict[str, Any]:
    order = gdata.gift_order(service._id(order_id, "gift order"))
    if order is None or order["mode"] != "live":
        cf.missing("gift order", str(order_id))
    if "posted_at" not in order:
        raise InputError(f"{order['order_ref']} is a real gift: switch INSTAGRAM_GIFT_AMAZON on.")
    return order


def _forget_address(order: Mapping[str, Any]) -> None:
    """Delete the held address and note; when that fails the daily clean-up does it."""
    try:
        gdata.drop_held([order["id"]])
    except SupabaseError as e:
        log.warning(
            "Instagram gift %s: held address not deleted (%s).", order["order_ref"], e.state
        )


def _forget_received(order: Mapping[str, Any]) -> None:
    """Amazon has the gift: the address the creator sent for it goes too. A link made after this
    gift was sent is for another gift and stays."""
    try:
        gdata.drop_address_link_made_before(order["collab_id"], str(order["posted_at"]))
    except SupabaseError as e:
        if not gdata.not_set_up(e):
            log.warning(
                "Instagram gift %s: received address not deleted (%s).",
                order["order_ref"],
                e.state,
            )


def _already_text(order: Mapping[str, Any]) -> str:
    ref = order["order_ref"]
    if order["state"] in AT_AMAZON:
        return f"{ref} is already with Amazon. Nothing more was sent."
    if order["state"] == "checking":
        return f"{ref} is already being sent. Nothing more was sent."
    return f"{ref} was not sent again: it is {order['state'].replace('_', ' ')}."


def _stored_reason(e: AmazonError) -> str:
    """Our words and Amazon's code, never Amazon's text (it can repeat the address)."""
    return f"Amazon refused it ({e.code or e.status or 'no answer'})"


def _log_refusal(what: str, order: Mapping[str, Any], e: AmazonError) -> None:
    status = e.status or "no answer"
    log.warning("Instagram gift %s: %s: Amazon %s %s", order["order_ref"], what, status, e.code)


def _answer(order: dict[str, Any], text: str, *, sent: bool = False) -> dict[str, Any]:
    return {"order": gs.order_view(order), "message": text, "sent": sent}

"""How many gifts went out, what they were worth, and what came back (owner, 22 Dec 2026;
docs/plans/instagram-gift-go-live.md, 2.5, 2.6 and 4.6): plain rules on plain records, no database.

A gift counts on the day it was sent, on its store's own calendar. One that never shipped
(cancelled, refused, or not filled by Amazon) counts as nothing; a lost or returned one still
counts. Worth = Amazon's listed price at sending x quantity + Amazon's fee quote, in whole US cents.
A gift with a price or fee missing, or in another currency, is never guessed: it is counted among
the gifts, left out of the money, and the answer says how many were.

A gift cost typed by hand on a round counts too, unless the team said it is the same gift as the
round's real order. Sales minus gift worth is NOT profit: the products sold also cost money.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final
from zoneinfo import ZoneInfo

from . import gifts

CURRENCY: Final = "USD"  # MCF gifts ship in the United States only (G6), so Amazon quotes dollars

Row = dict[str, Any]


# ------------------------------------------------------------------------------------- one gift
def counts(order: Mapping[str, Any], parcels: list[Row]) -> bool:
    """Whether the gift went out: a parcel left, or Amazon has it and can still ship it."""
    if order.get("mode") != "live" or order["state"] == "cancelled":
        return False
    if any(gifts.has_left(p) for p in parcels):
        return True
    if order["state"] not in ("with_amazon", "cancelling"):
        return False
    status = str(parcels[0].get("order_status") or "").upper() if parcels else ""
    return status != "CANCELLED" and status not in gifts.NEVER_SHIPS


def sent_on(order: Mapping[str, Any], zone: str) -> date:
    """The store's day the gift was sent, the same day as the round's Gift sent date."""
    moment = order.get("posted_at") or order.get("accepted_at") or order["created_at"]
    return datetime.fromisoformat(str(moment)).astimezone(ZoneInfo(zone)).date()


def worth_of(order: Mapping[str, Any]) -> Row | None:
    """The gift's product value, fee and worth in US cents, or None when they cannot be added."""
    found = gifts.worth(order)
    if found["worth_cents"] is None or order.get("currency") != CURRENCY:
        return None
    return {**found, "fee_cents": int(order["fee_cents"])}


def units(order: Mapping[str, Any]) -> int:
    return sum(int(x.get("quantity") or 0) for x in order.get("items") or [])


# ------------------------------------------------------------------------------------- the totals
def totals(orders: Iterable[Mapping[str, Any]], typed: Iterable[Mapping[str, Any]]) -> Row:
    """The figures at the top of Gift orders: the counted real gifts, then the costs typed by hand
    on rounds (`typed`: only the ones that count, see typed_counts)."""
    orders, typed = list(orders), list(typed)
    known = [w for w in map(worth_of, orders) if w is not None]
    costs = [int(r["gift_cost_cents"]) for r in typed if r["currency"] == CURRENCY]
    return {
        "gifts": len(orders),
        "units": sum(units(o) for o in orders),
        **{k: _known_sum(known, k, of=orders) for k in ("value_cents", "fee_cents", "worth_cents")},
        "left_out": len(orders) - len(known) + len(typed) - len(costs),
        "typed_rounds": len(costs),
        "typed_cents": sum(costs),
    }


def _known_sum(known: Sequence[Mapping[str, Any]], key: str, *, of: list[Any]) -> int | None:
    """The known amounts added up; None when there is something to add but nothing is known."""
    return sum(x[key] for x in known) if known or not of else None


def typed_counts(round_: Mapping[str, Any], *, has_order: bool) -> bool:
    """Whether the round's typed cost counts beside its real orders: always without one; with one,
    unless the team said it is the same gift."""
    if round_.get("gift_cost_cents") is None:
        return False
    return not (has_order and round_.get("gift_cost_same") is True)


# ------------------------------------------------------------------------------------- the result
def result_line(
    orders: list[Row],
    typed: list[Row],
    amazon: Iterable[Mapping[str, Any]],
    code: Mapping[str, Any] | None,
    *,
    tracked: bool,
    cost_known: bool,
    left_percent: int | None,
) -> Row:
    """What some gifts (one round's, or one creator's of one brand) brought in against their worth.

    `code` holds the code sales {orders, net_cents, currency}, or {available: False} when they could
    not be read, or None without a code. The result stays empty while something in it is unknown:
    a gift without a cost, or sales that could not be read."""
    t = totals(orders, typed)
    amazon = list(amazon)
    worth = (t["worth_cents"] or 0) + t["typed_cents"]
    from_code = _code_cents(code)
    known = cost_known and not t["left_out"] and from_code is not None
    from_amazon = sum(int(a["sales_cents"]) for a in amazon)
    line: Row = {
        "gifts": t["gifts"] + t["typed_rounds"],
        "worth_cents": worth if cost_known and not t["left_out"] else None,
        "amazon_clicks": sum(int(a["clicks"]) for a in amazon),
        "amazon_orders": sum(int(a["purchases"]) for a in amazon),
        "amazon_cents": from_amazon,
        "code_orders": None if from_code is None else int((code or {}).get("orders") or 0),
        "code_cents": from_code,
        "tracked": tracked,
        "result_cents": None,
        "profit_cents": None,
    }
    if known and tracked:
        sales = from_amazon + (from_code or 0)
        line["result_cents"] = sales - worth
        line["profit_cents"] = profit(sales, worth, left_percent)
    return line


def _code_cents(code: Mapping[str, Any] | None) -> int | None:
    """The code's net sales in US cents: 0 without a code, None when unknown or not in dollars."""
    if code is None:
        return 0
    if code.get("available") is False:
        return None
    cents = int(code.get("net_cents") or 0)
    return cents if not cents or code.get("currency") == CURRENCY else None


def profit(sales_cents: int, worth_cents: int, left_percent: int | None) -> int | None:
    """Estimated profit: what is left of the sales after product cost and Amazon's fees (the owner's
    percentage, L3), minus the gifts' worth. None until the owner gives the percentage."""
    if left_percent is None:
        return None
    left = (Decimal(sales_cents) * left_percent / 100).quantize(Decimal(1), ROUND_HALF_UP)
    return int(left) - worth_cents


def sum_lines(lines: Iterable[Mapping[str, Any]], left_percent: int | None) -> Row:
    """One brand's creators added up. Gifts nobody can follow (no link, no code) count in the worth
    and are named beside it; creators whose worth or sales are unknown are left out of the money, on
    both sides, and counted."""
    lines = list(lines)
    known = [x for x in lines if x["worth_cents"] is not None and x["code_cents"] is not None]
    untracked = [x for x in known if not x["tracked"]]
    worth = _known_sum(known, "worth_cents", of=lines)
    amazon = _known_sum(known, "amazon_cents", of=lines)
    code = _known_sum(known, "code_cents", of=lines)
    sums: Row = {
        "creators": len(lines),
        "gifts": sum(x["gifts"] for x in lines),
        "left_out": len(lines) - len(known),
        "worth_cents": worth,
        "amazon_cents": amazon,
        "code_cents": code,
        "untracked": len(untracked),
        "untracked_cents": sum(x["worth_cents"] for x in untracked),
        "result_cents": None,
        "profit_cents": None,
    }
    if worth is not None and amazon is not None and code is not None:
        sums["result_cents"] = amazon + code - worth
        sums["profit_cents"] = profit(amazon + code, worth, left_percent)
    return sums


def sum_brands(brands: Iterable[Mapping[str, Any]]) -> Row:
    """Both brands added up; the profit only when every brand with gifts has its percentage."""
    brands = [b for b in brands if b["creators"]]
    counts = ("creators", "gifts", "left_out", "untracked", "untracked_cents")
    money = ("worth_cents", "amazon_cents", "code_cents", "result_cents")
    known = [b for b in brands if b["worth_cents"] is not None]
    out: Row = {k: sum(b[k] for b in brands) for k in counts}
    out |= {k: _known_sum(known, k, of=brands) for k in money}
    profits = [b["profit_cents"] for b in brands]
    out["profit_cents"] = sum(profits) if profits and None not in profits else None
    return out

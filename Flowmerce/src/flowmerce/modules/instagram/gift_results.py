"""Instagram > Gift orders: the totals at the top and the results by creator (owner, 22 Dec 2026,
"build part 4"; docs/plans/instagram-gift-go-live.md, 2.5 and 2.6).

Both look at the gifts SENT in the chosen period, and at everything those gifts brought in so far:
Amazon's sales from each gift's tagged link, and our own store's sales with the creator's code,
counted exactly as on Collaborations (the same rounds, windows and reads).

Errors: the list of orders fails loudly. When only its totals cannot be read the list still shows,
the card says so and the log says why. The results fail loudly; code sales that cannot be read show
as not available, and no result is worked out from them.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import collab_service, data, gift_links, gift_money, gift_service, service
from . import creator_data as cdata
from . import creator_frame as cf
from . import gift_data as gdata
from . import gift_result_data as rdata
from .config import gift_results_on
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

PERIODS: Final = collab_service.PERIODS
DEFAULT_PERIOD: Final = 90
LINES_AT_MOST: Final = 200
Row = dict[str, Any]
Key = tuple[str | None, str]  # a creator (None: forgotten) and a store


def orders_page(brand: str, period: int, page: int, now: datetime) -> Row:
    """A page of gift orders; with INSTAGRAM_GIFT_RESULTS on also the period's totals, and which
    listed gifts have left without an Amazon link."""
    if not gift_results_on():
        return gift_service.gift_orders_page(brand, page)
    days = _days(period)
    out, shown = together(
        lambda: gift_service.gift_orders_page(brand, page),
        lambda: _totals_or_why(brand, days, now),
    )
    links = shown.pop("links", None)
    if links is not None:
        out["orders"] = [_with_link(o, links) for o in out["orders"]]
    return {**out, "totals": shown}


def _with_link(order: Row, links: Mapping[str, str]) -> Row:
    gone = order.get("shown_state") in ("shipped", "delivered")
    return {**order, "link_missing": gone and order["id"] not in links}


def _totals_or_why(brand: str, days: int, now: datetime) -> Row:
    try:
        return {"state": "ok", **_totals(brand, days, now)}
    except SupabaseError as e:
        if rdata.not_set_up(e):
            return {"state": "no_table", "days": days}
        log.warning("Instagram gifts: the totals were not read (%s).", e.state)
        return {"state": "unavailable", "days": days}


def _totals(brand: str, days: int, now: datetime) -> Row:
    stores = {s["id"]: s for s in service._stores(brand)}
    first, last = collab_service._results_span(now, days)
    sent, typed, links = together(
        lambda: _counted_gifts(stores),
        lambda: rdata.typed_costs(list(stores), first, last),
        rdata.links,
    )
    with_order = {o["collab_id"] for o in sent}
    costs = _costs_that_count(typed, with_order, stores)
    span = {"days": days, "first": first.isoformat(), "last": last.isoformat()}
    figures = gift_money.totals([o for o in sent if first <= o["sent_on"] <= last], costs)
    return {**span, **figures, "links": links}


def _counted_gifts(stores: Mapping[str, Row]) -> list[Row]:
    """Every real gift that went out, with the day it was sent."""
    orders, parcels = together(lambda: rdata.gifts_of(list(stores)), gdata.all_parcels)
    of_order: dict[str, list[Row]] = {}
    for p in parcels:
        of_order.setdefault(p["order_id"], []).append(p)
    return [
        {**o, "sent_on": gift_money.sent_on(o, stores[o["store_id"]]["timezone"])}
        for o in orders
        if gift_money.counts(o, of_order.get(o["id"], []))
    ]


def _costs_that_count(
    rounds: list[Row], with_order: set[str], stores: Mapping[str, Row]
) -> list[Row]:
    return [
        {**r, "currency": stores[r["store_id"]]["currency"]}
        for r in rounds
        if gift_money.typed_counts(r, has_order=r["id"] in with_order)
    ]


# ------------------------------------------------------------------------- the results by creator
def results(brand: str, period: int, now: datetime) -> Row:
    """What the gifts sent in the period brought in against their worth: a line per creator and
    brand, each brand added up, and the total."""
    days = _days(period)
    stores = {s["id"]: s for s in service._stores(brand)}
    first, last = collab_service._results_span(now, days)
    frame, sent, rounds, typed, links, sold, stored = together(
        lambda: cf.page_frame(list(stores.values()), now),
        lambda: _counted_gifts(stores),
        lambda: cdata.collabs_gifted(list(stores), first, last),
        lambda: rdata.typed_costs(list(stores), first, last),
        rdata.links,
        rdata.link_totals,
        lambda: data.settings(next(iter(stores.values()))["workspace_id"]),
    )
    with_order = {o["collab_id"] for o in sent}
    costs = _costs_that_count(typed, with_order, stores)
    orders = [o for o in sent if first <= o["sent_on"] <= last]
    rounds = _rounds_of_these_gifts(rounds, orders, costs, with_order)
    code, available = collab_service.period_code_results(list(stores.values()), frame, rounds)
    gathered = _Gathered(
        orders=orders,
        rounds=rounds,
        costs=costs,
        links=links,
        sold={s["order_id"]: s for s in sold},
        code=code,
        code_read=available,
    )
    margins = gift_links.margins_of(stored)
    lines = [gathered.line(key, margins) for key in gathered.creators()]
    brands = {
        b: gift_money.sum_lines([x for x in lines if x["brand"] == b], margins.get(b))
        for b in (service._brand_of(i) for i in stores)
    }
    return {
        "days": days,
        "first": first.isoformat(),
        "last": last.isoformat(),
        "code_read": available,
        "left_percent": margins,
        "brands": brands,
        "total": gift_money.sum_brands(brands.values()),
        "creators": sorted(lines, key=_best_first)[:LINES_AT_MOST],
        "creators_total": len(lines),
    }


def _rounds_of_these_gifts(
    dated: list[Row], orders: list[Row], costs: list[Row], with_order: set[str]
) -> list[Row]:
    """The rounds of the gifts that count here, so a gift's worth stands beside its round's sales. A
    round can be dated on the other side of the period's first day than its order (a second gift, or
    a date typed by hand): it goes with its order, with all its code sales (a
    code does not say which gift it belongs to). A round without any cost stays, as unknown."""
    here = {o["collab_id"] for o in orders} | {r["id"] for r in costs}
    kept = [r for r in dated if r["id"] in here or r["id"] not in with_order]
    missing = sorted(here - {r["id"] for r in kept})
    return kept + rdata.rounds_of(missing)


class _Gathered:
    """Everything read for the results, put together per creator and store."""

    def __init__(
        self,
        *,
        orders: list[Row],
        rounds: list[Row],
        costs: list[Row],
        links: Mapping[str, str],
        sold: Mapping[str, Row],
        code: Mapping[str, Mapping[str, Any]],
        code_read: bool,
    ) -> None:
        self.links, self.sold, self.code, self.code_read = links, sold, code, code_read
        self.orders = _grouped(orders, lambda o: _key(o["collab"] or {}, o["store_id"]))
        self.rounds = _grouped(rounds, lambda r: _key(r, r["store_id"]))
        self.costs = _grouped(costs, lambda r: _key(r, r["store_id"]))

    def creators(self) -> list[Key]:
        return list(dict.fromkeys([*self.orders, *self.rounds]))

    def line(self, key: Key, margins: Mapping[str, int]) -> Row:
        orders, rounds = self.orders.get(key, []), self.rounds.get(key, [])
        costs = self.costs.get(key, [])
        sold = [self.sold[o["id"]] for o in orders if o["id"] in self.sold]
        coded = [r for r in rounds if r.get("discount_code") or r.get("kept_code_orders")]
        linked = any(o["id"] in self.links for o in orders)
        brand = service._brand_of(key[1])
        return {
            "creator_id": key[0],
            "handle": _handle(orders, rounds),
            "label": None if key[0] else collab_service.REMOVED,
            "brand": brand,
            **gift_money.result_line(
                orders,
                costs,
                sold,
                self._code_sales(coded),
                tracked=bool(coded or linked or sold),
                cost_known=_every_gift_has_a_cost(orders, rounds, costs),
                left_percent=margins.get(brand),
            ),
        }

    def _code_sales(self, coded: list[Row]) -> Row | None:
        if not coded:
            return None
        if not self.code_read:
            return {"available": False}
        found = [self.code[str(r["id"])] for r in coded if str(r["id"]) in self.code]
        paid_in = {str(x["currency"]) for x in found if x["net_cents"]}
        return {
            "orders": sum(int(x["orders"]) for x in found),
            "net_cents": sum(int(x["net_cents"]) for x in found),
            "currency": paid_in.pop() if len(paid_in) == 1 else "",
        }


def _every_gift_has_a_cost(orders: list[Row], rounds: list[Row], costs: list[Row]) -> bool:
    explained = {o["collab_id"] for o in orders} | {r["id"] for r in costs}
    return all(r["id"] in explained for r in rounds)


def _key(round_: Mapping[str, Any], store_id: str) -> Key:
    creator = round_.get("creator_id")
    return (str(creator) if creator else None, store_id)


def _grouped(rows: list[Row], key: Any) -> dict[Key, list[Row]]:
    out: dict[Key, list[Row]] = {}
    for r in rows:
        out.setdefault(key(r), []).append(r)
    return out


def _handle(orders: list[Row], rounds: list[Row]) -> str | None:
    creators = [*((o["collab"] or {}).get("creator") for o in orders)]
    creators += [r.get("creator") for r in rounds]
    return next((c["handle"] for c in creators if c), None)


def _best_first(line: Row) -> tuple[Any, ...]:
    """The best result first; then those without one, the most sales first."""
    result, sales = line["result_cents"], line["amazon_cents"] + (line["code_cents"] or 0)
    return (result is None, -(result or 0), -sales, str(line["handle"] or "~"), line["brand"])


def _days(period: int) -> int:
    if period not in PERIODS:
        raise InputError(f"Choose a period of {', '.join(map(str, PERIODS))} days.")
    return period

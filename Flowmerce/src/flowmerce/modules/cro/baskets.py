"""Basket analysis for CRO > Products: what people buy together, and which pairs make good bundles.
Managers' request 10 Dec 2026, built behind CRO_BUNDLES (off by default).

From the order copy the Products tab already reads (cancelled orders left out), for the chosen days.
Each order is a basket of products (two variants of one product are one product). For a pair A, B,
with N orders in the days:
    support      = orders with both / N                      (how common the pair is)
    confidence   = orders with both / orders with A          (if A is in the basket, the chance
                   B is too; given both ways)
    lift         = support / (share of orders with A x share with B)
                   1 = together as often as chance would give; 2 = twice as often
    revenue      = what A and B brought in those orders (units x price before discounts, in
                   cents, rounded once per line), $ and % of all product revenue in the days
The same is worked out per product family (quilts, table runners ...), from each product's family.

Bundle ideas: only pairs bought together in at least MIN_BUNDLE_ORDERS orders, and more often than
chance (lift above 1). Fewer orders than that is chance, so no idea is given. Two rankings of the
same ideas: by lift (the strongest link; on 10 Dec 2026 these were matching sets such as a quilt
and its pillow cover) and by revenue (the pairs that bring in the most), each top IDEA_LIMIT.
Nothing here looks at stock: every print is made to order (owner, 9 Dec 2026).

Errors: pure figures from data already read, so nothing new can fail; with no orders every list is
empty and the screen says so.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from .data import Line, Snapshot
from .metrics import live
from .periods import Window
from .traffic import rate

MIN_BUNDLE_ORDERS = 5  # a pair needs this many orders together before it is suggested
MIN_PAIR_ORDERS = 2  # a pair bought together only once is chance (Bundles and Bought together)
LIST_LIMIT = 15  # rows per table (owner rule: long lists 15 rows)
IDEA_LIMIT = 8

Family = Callable[[str, str], str]  # (title, product type) -> family name


@dataclass(frozen=True)
class Item:
    """One product (or family) in one order, with what it brought in that order."""

    name: str
    cents: int


Basket = dict[str, Item]  # key (product_key or family) -> item


def product_key(line: Line) -> str:
    """Which product a line is: its Shopify product id, else its title (a deleted product). Two
    products may share a title, so the id comes first."""
    return f"id:{line.product_id}" if line.product_id is not None else f"title:{line.title.lower()}"


def analysis(snap: Snapshot, w: Window, family: Family) -> dict[str, Any]:
    """Pairs of products and of product families bought together in the window, and bundle
    ideas (pure)."""
    keep = {o.id for o in live(snap.orders, w)}
    by_product, by_family = _baskets(snap, keep, family)
    total_cents = sum(i.cents for b in by_product for i in b.values())
    pairs = pair_rows(by_product, len(keep), total_cents)
    ideas = [p for p in pairs if _bundle_worthy(p)]
    by_lift = sorted(ideas, key=lambda p: (-p["lift"], -p["revenue"], p["a"], p["b"]))
    by_revenue = sorted(ideas, key=lambda p: (-p["revenue"], -p["lift"], p["a"], p["b"]))
    return {
        "orders": len(keep),
        "multi_product_orders": sum(1 for b in by_product if len(b) > 1),
        "total_revenue": total_cents / 100,
        "min_bundle_orders": MIN_BUNDLE_ORDERS,
        "min_pair_orders": MIN_PAIR_ORDERS,
        "ideas_by_lift": by_lift[:IDEA_LIMIT],
        "ideas_by_revenue": by_revenue[:IDEA_LIMIT],
        "idea_count": len(ideas),
        "pairs": _top(pairs),
        "pair_count": len(pairs),
        "families": _top(pair_rows(by_family, len(keep), total_cents)),
    }


def pair_rows(baskets: list[Basket], orders: int, total_cents: int) -> list[dict[str, Any]]:
    """Every pair seen in at least MIN_PAIR_ORDERS baskets, with support, confidence both ways,
    lift and revenue (pure). `orders` counts every order, single-item ones too."""
    t = _tally(baskets, orders, total_cents)
    return [_pair(t, x, y) for (x, y), n in t.together.items() if n >= MIN_PAIR_ORDERS]


# ------------------------------------------------------------------------------------ helpers
def _bundle_worthy(p: dict[str, Any]) -> bool:
    """Bought together often enough to trust, and more often than chance."""
    return bool(p["orders_together"] >= MIN_BUNDLE_ORDERS and p["lift"] > 1)


def _baskets(snap: Snapshot, keep: set[int], family: Family) -> tuple[list[Basket], list[Basket]]:
    """Each kept order as a basket of products and a basket of families."""
    products: dict[int, Basket] = {}
    families: dict[int, Basket] = {}
    for ln in snap.lines:
        if ln.order_id not in keep:
            continue
        cents = round(ln.quantity * ln.unit_price * 100)
        _add(products.setdefault(ln.order_id, {}), product_key(ln), ln.title, cents)
        fam = family(ln.title, ln.product_type)
        _add(families.setdefault(ln.order_id, {}), fam, fam, cents)
    return list(products.values()), list(families.values())


def _add(basket: Basket, key: str, name: str, cents: int) -> None:
    had = basket.get(key)
    basket[key] = Item(had.name if had else name, (had.cents if had else 0) + cents)


@dataclass(frozen=True)
class _Tally:
    orders: int  # all orders in the days
    total_cents: int  # all product revenue in the days
    single: Counter[str]  # orders per key
    together: Counter[tuple[str, str]]  # orders per pair (keys sorted)
    cents: Counter[tuple[str, str]]  # what both brought in those orders
    names: dict[str, str]


def _tally(baskets: list[Basket], orders: int, total_cents: int) -> _Tally:
    t = _Tally(orders, total_cents, Counter(), Counter(), Counter(), {})
    for b in baskets:
        t.single.update(b.keys())
        t.names.update({k: i.name for k, i in b.items()})
        for x, y in combinations(sorted(b), 2):
            t.together[(x, y)] += 1
            t.cents[(x, y)] += b[x].cents + b[y].cents
    return t


def _pair(t: _Tally, x: str, y: str) -> dict[str, Any]:
    """One pair's row; A is the product (or family) in more orders."""
    a, b = (x, y) if (t.single[x], y) >= (t.single[y], x) else (y, x)
    n, a_orders, b_orders = t.together[(x, y)], t.single[a], t.single[b]
    lift = (n * t.orders) / (a_orders * b_orders)  # = support / (share A x share B)
    return {
        "key": f"{x}|{y}",  # unique even when two products share a title
        "a": t.names[a],
        "b": t.names[b],
        "orders_together": n,
        "a_orders": a_orders,
        "b_orders": b_orders,
        "support": rate(n, t.orders, 2),
        "confidence_a_b": rate(n, a_orders, 1),
        "confidence_b_a": rate(n, b_orders, 1),
        "lift": round(lift, 2),
        "revenue": t.cents[(x, y)] / 100,
        "revenue_share": rate(t.cents[(x, y)], t.total_cents, 1),
    }


def _top(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """Most orders together first, then the stronger link."""
    ordered = sorted(rows, key=lambda p: (-p["orders_together"], -p["lift"], p["a"], p["b"]))
    return ordered[:LIST_LIMIT]

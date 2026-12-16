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

Trust check (owner, 14 Dec 2026; docs/plans/cro-basket-analysis.md phase 1; `trusted_analysis`,
used only with CRO_BASKET_RULES on): every pair bought together at least once gets the one-sided
chance of being together that often if buyers picked independently (basket_stats; a pair together
no more often than chance is not tested and gets chance 1). The correction (Bonferroni: each chance
times the number of pairs) runs over every pair bought together at least once, before any list is
cut, so a Real link means we are 95% sure not even one listed link is luck (owner, 14 Dec 2026: "few
but highly accurate ideas"; measured that day it kept 68 of Ridhi's 92 sixty-day ideas). Products
and families are corrected each on their own. Labels: Too few orders (under MIN_LINK_ORDERS
together; wins over the rest), Real link (corrected chance under CHANCE_LIMIT), Looks linked, could
be luck (only the uncorrected chance under it), Could be chance. Extra orders = orders together
minus what chance gives (leverage counted in orders). Bundle ideas then need a Real link instead of
lift above 1.

Sets of three (owner, 16 Dec 2026; plan phase 3; `trusted_analysis` only): for a set A, B, C the
rule "orders with A and B also had C" (A + B -> C):
    support    = orders with all three / N
    confidence = orders with all three / orders with A and B
    lift       = orders with all three x N / (orders with A and B x orders with C)
Each set shows the one rule of its three with the highest confidence (the item most likely to be
added), tested like a pair on "A and B: yes/no" x "C: yes/no" and corrected (Bonferroni) over every
set counted. Counted the standard Apriori way: only sets whose three pairs are each in
MIN_LINK_ORDERS+ orders, which loses nothing (a set is never in more orders than its pairs). Orders
with more than MAX_SET_PRODUCTS products are left out of the whole count, N and the single counts
included, so every figure has the same base (how many is shown); this needs its own pass over the
baskets. Sets need MIN_LINK_ORDERS+ orders, top LIST_LIMIT by orders; nothing is listed unless the
days hold MIN_ORDERS_WITH_THREE orders with 3+ products (Ridhi has about 400 in 60 days, CPC under
100), and the screen then says there are too few.

Errors: pure figures from data already read, so nothing new can fail (the trust check raises only on
impossible counts, which the tally cannot produce); with no orders every list is empty and the
screen says so. Each pair also carries its chance before and after the correction: the label is
worked out from them, and they let anyone check a label by hand (two numbers, at most 15 rows).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from itertools import combinations
from typing import Any

from .basket_stats import corrected, more_than_chance
from .data import Line, Snapshot
from .metrics import live
from .periods import Window
from .traffic import rate

MIN_BUNDLE_ORDERS = 5  # a pair needs this many orders together before it is suggested
MIN_PAIR_ORDERS = 2  # a pair bought together only once is chance (Bundles and Bought together)
LIST_LIMIT = 15  # rows per table (owner rule: long lists 15 rows)
IDEA_LIMIT = 8
MIN_LINK_ORDERS = MIN_BUNDLE_ORDERS  # a link the team acts on needs repeat orders (owner, 14 Dec)
CHANCE_LIMIT = 0.05  # a pair under this chance of being luck counts as linked (owner, 14 Dec)
# Real link, Looks linked, Could be chance, Too few orders
TRUST_LABELS = ("real", "maybe", "chance", "few")
MAX_SET_PRODUCTS = 12  # orders with more products are left out of sets of three (owner, 16 Dec)
MIN_ORDERS_WITH_THREE = 300  # sets of three are listed only with this many 3+ product orders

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
    return _report(snap, w, family, pair_rows, _bundle_worthy)[0]


def trusted_analysis(snap: Snapshot, w: Window, family: Family) -> dict[str, Any]:
    """The same report with the trust check: every pair gets a trust label and extra orders, and
    bundle ideas need a real link (pure; CRO_BASKET_RULES)."""
    out, pairs, by_product = _report(snap, w, family, trusted_pair_rows, _real_link)
    return {
        **out,
        "trust": {"min_orders": MIN_LINK_ORDERS, "chance_limit": CHANCE_LIMIT},
        "trust_counts": _trust_counts(pairs),
        "sets": sets_of_three(by_product, out["orders"]),
    }


def pair_rows(baskets: list[Basket], orders: int, total_cents: int) -> list[dict[str, Any]]:
    """Every pair seen in at least MIN_PAIR_ORDERS baskets, with support, confidence both ways,
    lift and revenue (pure). `orders` counts every order, single-item ones too."""
    t = _tally(baskets, orders, total_cents)
    return [_pair(t, x, y) for (x, y), n in t.together.items() if n >= MIN_PAIR_ORDERS]


def trusted_pair_rows(baskets: list[Basket], orders: int, total_cents: int) -> list[dict[str, Any]]:
    """pair_rows plus trust and extra orders. The correction runs over every pair bought together
    at least once, so pairs left out of the list still count (pure)."""
    t = _tally(baskets, orders, total_cents)
    chance = {k: _chance(t, *k) for k in t.together}
    fixed = dict(zip(chance, corrected(list(chance.values())), strict=True))
    listed = [k for k, n in t.together.items() if n >= MIN_PAIR_ORDERS]
    return [{**_pair(t, *k), **_trust(t, *k, chance[k], fixed[k])} for k in listed]


def sets_of_three(baskets: list[Basket], orders: int) -> dict[str, Any]:
    """Sets of three products bought together, each as its strongest rule A + B -> C with trust
    (pure). `baskets` are the products of every kept order that has lines, and `orders` counts
    every kept order, as for pairs; N is `orders` less those over MAX_SET_PRODUCTS products, which
    also do not count towards MIN_ORDERS_WITH_THREE."""
    kept = [b for b in baskets if len(b) <= MAX_SET_PRODUCTS]
    with_three = sum(1 for b in kept if len(b) >= 3)
    out: dict[str, Any] = {
        "max_products": MAX_SET_PRODUCTS,
        "left_out": len(baskets) - len(kept),
        "orders_with_three": with_three,
        "min_orders_with_three": MIN_ORDERS_WITH_THREE,
        "enough": with_three >= MIN_ORDERS_WITH_THREE,
        "set_count": 0,
        "rows": [],
    }
    if not out["enough"]:
        return out
    t = _tally(kept, orders - (len(baskets) - len(kept)), 0)
    frequent = {k for k, n in t.together.items() if n >= MIN_LINK_ORDERS}
    sets: Counter[tuple[str, str, str]] = Counter()
    for b in kept:
        for trio in combinations(sorted(b), 3):
            if all(p in frequent for p in combinations(trio, 2)):
                sets[trio] += 1
    rules = {trio: _best_rule(t, trio, n) for trio, n in sets.items()}
    fixed = dict(zip(rules, corrected([r["chance"] for r in rules.values()]), strict=True))
    rows = []
    for trio, r in rules.items():
        if r["orders_together"] < MIN_LINK_ORDERS:
            continue
        rows.append({**r, "corrected_chance": fixed[trio],
                     "trust": _label(r["orders_together"], r["chance"], fixed[trio])})  # fmt: skip
    rows.sort(key=lambda r: (-r["orders_together"], -r["lift"], r["key"]))
    return {**out, "set_count": len(rows), "rows": rows[:LIST_LIMIT]}


# ------------------------------------------------------------------------------------ helpers
Rows = Callable[[list[Basket], int, int], list[dict[str, Any]]]


def _report(
    snap: Snapshot, w: Window, family: Family, rows: Rows, worthy: Callable[[dict[str, Any]], bool]
) -> tuple[dict[str, Any], list[dict[str, Any]], list[Basket]]:
    """The Bundles answer, with pairs from `rows` and ideas chosen by `worthy`; every product
    pair listed (2+ orders), before the 15-row cut; and the product baskets."""
    keep = {o.id for o in live(snap.orders, w)}
    by_product, by_family = _baskets(snap, keep, family)
    total_cents = sum(i.cents for b in by_product for i in b.values())
    pairs = rows(by_product, len(keep), total_cents)
    ideas = [p for p in pairs if worthy(p)]
    by_lift = sorted(ideas, key=lambda p: (-p["lift"], -p["revenue"], p["a"], p["b"]))
    by_revenue = sorted(ideas, key=lambda p: (-p["revenue"], -p["lift"], p["a"], p["b"]))
    out = {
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
        "families": _top(rows(by_family, len(keep), total_cents)),
    }
    return out, pairs, by_product


def _best_rule(t: _Tally, trio: tuple[str, str, str], n: int) -> dict[str, Any]:
    """The set's rule A + B -> C with the highest confidence, which is the one whose pair A, B is
    in the fewest orders (ties: the third item's key first in order); with support, lift and its
    chance of being luck. `trio` is sorted, so the pair left without C is sorted too."""

    def pair_without(c: str) -> tuple[str, str]:
        x, y = (k for k in trio if k != c)
        return (x, y)

    c = min(trio, key=lambda c: (t.together[pair_without(c)], c))
    both, third = t.together[pair_without(c)], t.single[c]
    a, b = sorted(pair_without(c), key=lambda k: (-t.single[k], k))  # A is in more orders
    chance = 1.0 if n * t.orders <= both * third else more_than_chance(n, both, third, t.orders)
    return {
        "key": "|".join(trio),
        "a": t.names[a],
        "b": t.names[b],
        "then": t.names[c],
        "orders_together": n,
        "ab_orders": both,
        "support": rate(n, t.orders, 2),
        "confidence": rate(n, both, 1),
        "lift": round(n * t.orders / (both * third), 2),
        "chance": chance,
    }


def _bundle_worthy(p: dict[str, Any]) -> bool:
    """Bought together often enough to trust, and more often than chance."""
    return bool(p["orders_together"] >= MIN_BUNDLE_ORDERS and p["lift"] > 1)


def _real_link(p: dict[str, Any]) -> bool:
    """A real link: enough orders together, and unlikely to be luck after the correction."""
    return bool(p["trust"] == "real")


def _chance(t: _Tally, x: str, y: str) -> float:
    """The chance a pair is together this often by luck; 1 when it is together no more often
    than chance gives (not tested)."""
    both, a, b = t.together[(x, y)], t.single[x], t.single[y]
    if both * t.orders <= a * b:
        return 1.0
    return more_than_chance(both, a, b, t.orders)


def _trust(t: _Tally, x: str, y: str, chance: float, fixed: float) -> dict[str, Any]:
    """A pair's trust label and its orders together beyond chance."""
    both = t.together[(x, y)]
    expected = t.single[x] * t.single[y] / t.orders
    return {
        "trust": _label(both, chance, fixed),
        "chance": chance,
        "corrected_chance": fixed,
        "extra_orders": round(both - expected, 1),
    }


def _label(both: int, chance: float, fixed: float) -> str:
    """Too few orders wins; then real (corrected), maybe (uncorrected only), else chance."""
    if both < MIN_LINK_ORDERS:
        return "few"
    if fixed < CHANCE_LIMIT:
        return "real"
    if chance < CHANCE_LIMIT:
        return "maybe"
    return "chance"


def _trust_counts(pairs: list[dict[str, Any]]) -> dict[str, int]:
    """How many listed pairs (2+ orders) carry each trust label."""
    counts = Counter(p["trust"] for p in pairs)
    return {k: counts[k] for k in TRUST_LABELS}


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

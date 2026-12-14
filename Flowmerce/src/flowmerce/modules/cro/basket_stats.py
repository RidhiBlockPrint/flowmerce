"""The chance checks behind CRO > Products basket analysis (owner, 14 Dec 2026;
docs/plans/cro-basket-analysis.md, phase 1).

Two plain functions, no reads:
    more_than_chance  Fisher's exact test, one-sided: if shoppers picked two products independently,
                      how likely is it to see them in at least this many orders together?
    corrected         Benjamini-Hochberg: when hundreds of pairs are checked at once, some look
                      linked by luck; this raises each chance so that at most about 5 in 100 of
                      the pairs under 5% are luck.

Errors: pure arithmetic on whole counts; impossible counts raise ValueError naming them.
"""

from __future__ import annotations

from collections.abc import Sequence
from math import exp, lgamma

STOP_SHARE = 1e-12  # the tail is summed until the next term adds less than this share of it


def more_than_chance(both: int, a: int, b: int, orders: int) -> float:
    """The chance of at least `both` orders with A and B, out of `orders`, when A is in `a` orders
    and B in `b` and buyers pick them independently (one-sided Fisher's exact test)."""
    _check(both, a, b, orders)
    most = min(a, b)
    likeliest = (a + 1) * (b + 1) // (orders + 2)  # the tail only falls after this count
    total = 0.0
    for k in range(both, most + 1):
        term = exp(_log_ways(a, k) + _log_ways(orders - a, b - k) - _log_ways(orders, b))
        total += term
        if k > likeliest and term < total * STOP_SHARE:
            break
    return min(total, 1.0)


def corrected(chances: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg corrected chances, in the order given."""
    m = len(chances)
    order = sorted(range(m), key=lambda i: chances[i])
    out = [1.0] * m
    running = 1.0
    for rank in range(m, 0, -1):  # from the largest chance down, never rising
        i = order[rank - 1]
        running = min(running, chances[i] * m / rank)
        out[i] = min(running, 1.0)
    return out


# ------------------------------------------------------------------------------------ helpers
def _log_ways(n: int, k: int) -> float:
    """log of "n choose k"."""
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def _check(both: int, a: int, b: int, orders: int) -> None:
    if not (0 <= both <= min(a, b) and max(a, b) <= orders and a + b - both <= orders):
        raise ValueError(
            f"Impossible basket counts: {both} together, {a} and {b} each, {orders} orders."
        )

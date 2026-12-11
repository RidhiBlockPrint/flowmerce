"""Published industry figures beside Drop points' cards (owner, 8 Dec 2026;
docs/plans/cro-drop-points.md).

Only figures that count the same thing the same way as our cards, from a source that measures
Shopify stores per visit: Littledata's medians for Home & Furniture Shopify stores (about 78 stores,
not only US; 31 Aug - 28 Nov 2026, published 2 Dec 2026; checked on littledata.io 8 Dec 2026). Three
lines, each with our own share counted the same way:
* Visits: visits that bought (all devices, mobile, desktop);
* Added to cart: visits that added to cart (all devices only: no device split for Home & Furniture);
* Bought: checkouts that bought (all devices only: the published device split, 63% mobile against
  32% desktop for all stores, looks reversed, so it is left out).
Viewed a product, Reached checkout and Seen have no published figure, so they get no line; a figure
is never estimated. Only the whole store gets lines, not a single landing page.

The table is fixed (no reads, nothing can fail). When Littledata publishes a new period, update the
figures, SOURCE and the date checked by hand, and the demo copy (`DP_INDUSTRY` in
frontend/src/demo/modules/cro.js).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .traffic import rate

HOME_URL = "https://www.littledata.io/benchmarks/home"
CHECKOUT_URL = "https://www.littledata.io/benchmarks/checkout-completion-rate"
SOURCE = {
    "label": "Littledata, median of 78 Home & Furniture Shopify stores, 31 Aug - 28 Nov 2026",
    "url": HOME_URL,
    "checked": "2026-12-08",
}


@dataclass(frozen=True)
class Figure:
    """One published median: the card it sits on, our count that went on (`went`) and the count it
    is a share of (`of`), the median per device in %, and the best fifth of stores (all devices)."""

    card: str
    went: str
    of: str
    median: dict[str, float]
    top_fifth: float
    url: str


FIGURES = (
    Figure(
        card="visits",
        went="completed_checkout",
        of="visits",
        median={"all": 1.0, "mobile": 1.1, "desktop": 1.3},
        top_fifth=1.9,
        url=HOME_URL,
    ),
    Figure(
        card="added_to_cart",
        went="added_to_cart",
        of="visits",
        median={"all": 5.9},
        top_fifth=9.6,
        url=HOME_URL,
    ),
    Figure(
        card="completed_checkout",
        went="completed_checkout",
        of="reached_checkout",
        median={"all": 44.0},
        top_fifth=63.0,
        url=CHECKOUT_URL,
    ),
)


def lines(counts: dict[str, int], device: str) -> dict[str, dict[str, Any]]:
    """The Industry line of each card with a published figure for the device: the median, the best
    fifth (all devices only) and our own share counted the same way (pure)."""
    out: dict[str, dict[str, Any]] = {}
    for f in FIGURES:
        median = f.median.get(device)
        if median is None:
            continue
        out[f.card] = {
            "industry": median,
            "top_fifth": f.top_fifth if device == "all" else None,
            "ours": rate(counts.get(f.went, 0), counts.get(f.of, 0), 1),
            "url": f.url,
        }
    return out

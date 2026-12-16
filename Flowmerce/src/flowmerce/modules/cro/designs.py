"""Matching designs on CRO > Products > Bundles: orders where two products share one print.
Owner, 16 Dec 2026 ("start phase 2 matching designs"; docs/plans/cro-basket-analysis.md phase 2),
behind CRO_BASKET_DESIGNS (off by default; the trust check's switch is already on for the team).

Why: the trust check of 14 Dec 2026 showed shoppers match the print, not the product type
(tablecloths + napkins as types were at chance level, the same tablecloth and napkins in one print
6x to 15x). A pair needs 5+ orders of its own, so most prints never show there; grouped by print
they do.

The design name is read from the product title (tags are empty in the order copy, and Creative's
`print` tag is a style group, not a design):
  - the text after " - ", " – " or " — " when the title has one ("Cotton Block Print Tablecloth –
    Autumn Vine" -> Autumn Vine; a hyphen right after a product word counts too), otherwise, or
    when that text holds only a size or a set count ("- Large", "- Set of 4"), the text before it;
  - only the text before " with " ("Ruby Red Stripe With Red Scallop Pipping Round Tablecloth");
  - without the product words (FAMILIES in products.py, the one list of product kinds, singular or
    plural), the shape, size and finish words in FINISH_WORDS, "set of N" and "pack of N", words in
    brackets and words with a digit (18x18", 100%).
Titles with the same words in another order are one design ("Citrine Yellow" quilt and "Yellow
Citrine" tablecloth); "&" and "and" are ignored. Mixed, assorted, multi-colour and custom
products and pillow inserts have no design (NO_DESIGN_WORDS); plain napkins in a colour keep that
colour as their design. Measured 16 Dec 2026 over 60 days: 96.6% of
Ridhi's and 99.8% of CPC's sold lines got a design (the plan's gate was 8 in 10).

Figures, for the chosen days (cancelled orders left out, as on the rest of the card):
  matching_orders   orders with 2+ different products of one design
  share             of the orders with 2+ products, the share that are matching
  designs           per design (15 rows, most matching orders first): matching orders, the usual
                    product-type combination in them, and what that design's products brought in
                    them (price x units before discounts)
  named_line_share  sold lines that got a design, so the team sees what is left out

Errors: pure figures from orders already read, so nothing new can fail. A title without a design
name is left out of the designs and shows in named_line_share.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from .baskets import LIST_LIMIT, Family, line_cents, product_key
from .data import Snapshot
from .metrics import live
from .periods import Window
from .products import FAMILIES
from .traffic import rate

# Shape, size, make and finish words seen in both stores' titles (16 Dec 2026); not part of a print.
FINISH_WORDS = (
    "square & rectangle", "rectangle & square", "square", "rectangle", "round", "oval",
    "hand block printed", "hand block print", "block printed", "block print", "printed", "print",
    "hand", "cotton", "linen", "embroidery", "embroidered", "scalloped", "scallop", "piping",
    "pipping", "ruffle", "border", "plain", "bed", "throw", "cloth", "reversible", "quilted",
    "table", "cover", "holder", "chair", "desk", "organizer", "drink", "kitchen", "hanging",
    "ridhi",
)  # fmt: skip
NO_DESIGN_WORDS = frozenset({"mix", "mixed", "assorted", "random", "multi", "custom", "insert"})
SIZE_WORDS = frozenset({"small", "medium", "large", "xl", "king", "queen", "twin", "full"})
JOIN_WORDS = frozenset({"&", "and"})
TITLE_CACHE = 4096  # titles remembered (about 1 MB at most); both stores sold under 800 in 60 days

_DASH = re.compile(r"\s[-–—]\s")
_WITH = re.compile(r"\bwith\b")
_BRACKETS = re.compile(r"\(.*?\)")
_SET = re.compile(r"\b(?:set|pack)(?:\s+of)?(?:\s+\d+)?\b")  # "Set of 4", "Pack of 2", "Napkin Set"
_SPLIT = re.compile(r"[\s/,]+")
_KINDS = "|".join(re.escape(w.strip()) for w, _ in FAMILIES)
_GLUED = re.compile(rf"\b((?:{_KINDS})s?)-(?=\w)")  # "Embroidered Napkins-Rose Vine"
_NOT_DESIGN = sorted({w.strip() for w, _ in FAMILIES} | set(FINISH_WORDS), key=len, reverse=True)
_DROP = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, _NOT_DESIGN)) + r")s?(?![\w-])")


@lru_cache(maxsize=TITLE_CACHE)  # a store sells a few hundred titles, read again on every line
def design_words(title: str) -> tuple[str, ...]:
    """The design name's words in title order, lower case; () when the title names no design. The
    text after the dash first; when it holds no design (a size, a set count), the text before it."""
    low = _GLUED.sub(r"\1 - ", _SET.sub(" ", title.lower()))
    if NO_DESIGN_WORDS & set(_SPLIT.split(low)):
        return ()
    # "Quilt - Agate Green - King": the last part that holds a design
    for part in reversed(_DASH.split(low)):
        words = _part_words(part)
        if words:
            return words
    return ()


def _part_words(part: str) -> tuple[str, ...]:
    """The design words in one part of a title; () when only sizes or nothing is left."""
    t = _DROP.sub(" ", _WITH.split(_BRACKETS.sub(" ", part), maxsplit=1)[0])
    words = [w for w in _SPLIT.split(t) if _is_word(w)]
    while words and words[0] in JOIN_WORDS:
        words.pop(0)
    while words and words[-1] in JOIN_WORDS:
        words.pop()
    return () if SIZE_WORDS.issuperset(words) else tuple(words)


def _is_word(w: str) -> bool:
    """A design word: "&", "and", or letters with no digit (not "60x90", "100%" or a lone "-")."""
    return w in JOIN_WORDS or (any(c.isalpha() for c in w) and not any(c.isdigit() for c in w))


def design_key(words: tuple[str, ...]) -> str:
    """One key per design, whatever the word order: the words sorted, '&' and 'and' left out."""
    return " ".join(sorted(set(words) - JOIN_WORDS))


def design_name(words: tuple[str, ...]) -> str:
    """('apple', 'red', 'and', 'green') -> 'Apple Red & Green'."""
    return " ".join("&" if w in JOIN_WORDS else w.capitalize() for w in words)


def matching(snap: Snapshot, w: Window, family: Family) -> dict[str, Any]:
    """Orders in the window with 2+ products of one design, and the designs bought that way
    (pure)."""
    keep = {o.id for o in live(snap.orders, w)}
    orders: dict[int, _Order] = {}
    spellings: defaultdict[str, Counter[tuple[str, ...]]] = defaultdict(Counter)
    lines = named = 0
    for ln in snap.lines:
        if ln.order_id not in keep:
            continue
        lines += 1
        o = orders.setdefault(ln.order_id, _Order())
        o.products.add(product_key(ln))
        words = design_words(ln.title)
        if not words:
            continue
        named += 1
        key = design_key(words)
        spellings[key][words] += 1
        o.add(key, product_key(ln), family(ln.title, ln.product_type), line_cents(ln))
    tallies, matching_orders = _tally(orders.values())
    multi = sum(1 for o in orders.values() if len(o.products) > 1)
    rows = [_row(k, t, spellings[k]) for k, t in tallies.items()]
    rows.sort(key=lambda r: (-r["orders"], -r["revenue"], r["design"]))
    return {
        "orders": len(keep),
        "multi_product_orders": multi,
        "matching_orders": matching_orders,
        "share": rate(matching_orders, multi, 1),
        "designs": rows[:LIST_LIMIT],
        "design_count": len(rows),
        "named_line_share": rate(named, lines, 1),
    }


# ------------------------------------------------------------------------------------ helpers
@dataclass
class _Order:
    """One order: its products, and per design its products' family and revenue."""

    products: set[str] = field(default_factory=set)
    by_design: dict[str, dict[str, tuple[str, int]]] = field(default_factory=dict)

    def add(self, design: str, product: str, fam: str, cents: int) -> None:
        items = self.by_design.setdefault(design, {})
        had = items.get(product, (fam, 0))
        items[product] = (had[0], had[1] + cents)


@dataclass
class _Design:
    """One design's matching orders, their product-type combinations and revenue."""

    orders: int = 0
    combos: Counter[str] = field(default_factory=Counter)
    cents: int = 0


def _tally(orders: Iterable[_Order]) -> tuple[dict[str, _Design], int]:
    """Per design, the orders with 2+ of its products; and how many orders had any such design."""
    tallies: defaultdict[str, _Design] = defaultdict(_Design)
    matching_orders = 0
    for o in orders:
        matched = {k: items for k, items in o.by_design.items() if len(items) > 1}
        matching_orders += bool(matched)
        for k, items in matched.items():
            d = tallies[k]
            d.orders += 1
            d.combos[_combination(items)] += 1
            d.cents += sum(c for _, c in items.values())
    return tallies, matching_orders


def _combination(items: dict[str, tuple[str, int]]) -> str:
    """The product types in one matching order, e.g. 'Napkins + Tablecloths'."""
    return " + ".join(sorted({fam for fam, _ in items.values()}))


def _row(key: str, d: _Design, spellings: Counter[tuple[str, ...]]) -> dict[str, Any]:
    """One design's row, named by its most sold spelling."""
    combo, combo_orders = min(d.combos.items(), key=lambda kv: (-kv[1], kv[0]))
    words = min(spellings.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    return {
        "key": key,
        "design": design_name(words),
        "orders": d.orders,
        "combination": combo,
        "combination_orders": combo_orders,
        "revenue": d.cents / 100,
    }

"""Matching designs for CRO > Products (owner, 16 Dec 2026; docs/plans/cro-basket-analysis.md
phase 2): how often shoppers buy two products of one design (one print or colourway) in the same
order, used only with CRO_BASKET_RULES on.

The design is read from the product title, because the order copy has no design field (tags are
empty, and Creative's `print` tag is a style group, not a design):
- the text after " - " or an en/em dash when there is one ("Cotton Cloth Napkins - Agate Green");
- otherwise the title up to " With " ("Oatmeal Brown Stripe With Blush Beige Scallop Pipping Round
  Tablecloth"), without its product words ("Dark Salmon Pink Bed Pillow Cover").
The product words are the family words of `products.FAMILIES` (one list of product kinds) plus the
shape and finish words in `EXTRA_WORDS`. Mixed products ("Mix Random Embroidery Napkins") have
no design, and neither do custom or personalised orders, whose titles can carry a shopper's name
in any wording or spelling: any title with "custom", "personalised", "for" or "listing" is left
out, so those names are never shown. Sizes ("60x90") are never a design, and "Floral" stays in
the name so a floral print does not match a plain colour.

Measured on the whole order copies, 16 Dec 2026 (read-only): 97.5% of Ridhi's sold lines and
99.2% of CPC's get a design (the plan's gate was 8 in 10). That counts names given, not names
checked: the names were also read through by hand that day, and none held a shopper's name.

A design is a name, so two products are "one design" when their titles name the same print or
colour; the team checks a surprising row in the store. Figures, for the chosen days' kept orders:
- the orders with 2+ products, and how many of them hold two or more products of one design;
- per design (top LIST_LIMIT, most orders first): those orders, the usual combination of product
  families in them (for example Quilts + Pillow covers) and what the matching products brought in
  (units x price before discounts, in cents, rounded once per line).

Errors: pure figures from data already read, so nothing new can fail; with no orders the lists are
empty and the screen says so.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Callable
from typing import Any

from .baskets import product_key
from .data import Snapshot
from .metrics import live
from .periods import Window
from .products import FAMILIES
from .traffic import rate

LIST_LIMIT = 15  # rows (owner rule: long lists 15 rows)

# Words that name the kind of product, its shape or its finish rather than its design. Each also
# matches with a plural "s"; the family words come from products.FAMILIES.
EXTRA_WORDS = (
    "bed", "throw", "sham", "sham cover", "table", "kitchen", "chair", "drink", "lampshade",
    "oven mitt", "pot holder", "stocking", "christmas stocking", "tote", "shopping", "set",
    "round", "square", "rectangle", "oval",
    "embroidery", "embroidered", "border", "piping", "pipping", "ruffle", "scallop", "scalloped",
    "quilted", "reversible", "cotton", "100% cotton", "cloth", "hand", "hand-printed", "printed",
    "block print", "block printed", "hand block print", "hand block printed",
    "cover", "box cover", "plain", "edge", "handmade", "washable", "waffle", "dish", "dish cloth",
)  # fmt: skip
# A title with one of these has no design: mixed products, plain pillow inserts, and custom or
# personalised orders, whose titles can carry a shopper's name in any wording or spelling
# ("COSTOM LISTING FOR SHARYNE" was in Ridhi's copy on 16 Dec 2026), so any "for" or "listing" too.
NO_DESIGN = re.compile(
    r"\b(mix|mixed|assorted|random|for|listing)\b|\bpillow inserts?\b|\bcustom|\bpersonali[sz]ed\b",
    re.I,
)

# An en or em dash, or a hyphen with a space on at least one side ("Cover- Asparagus Green"); a
# hyphen inside a word ("Hand-Printed", "Fleur-de-lis") is not one.
_DASH = re.compile(r"\s*[–—]\s*|\s+-\s*|\s*-\s+")
# A "... Striped" pillow cover matches a "... Stripe" tablecloth.
_STRIPED = re.compile(r"\bstriped\b", re.I)
# "(Set of 2)", "(16x28 inch)", "60x90": counts and sizes, never a design
_COUNT = re.compile(
    r"\(?\b(set|pack) of \d+\)?|\([^)]*\)|\b\d+\s*[x\u00d7]\s*\d+(\s*(inch|in)\b)?", re.I
)
_WITH = re.compile(r"\s+with\s+", re.I)
_AND = re.compile(r"\s+and\s+", re.I)


def _words_pattern() -> re.Pattern[str]:
    words = {w.strip() for w, _ in FAMILIES} | set(EXTRA_WORDS)
    alts = "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True))
    return re.compile(rf"(?<![\w-])(?:{alts})s?(?![\w-])", re.I)


_WORDS = _words_pattern()
_JOINERS = re.compile(r"(?:\s*[&/]\s*)+")  # what is left of "Square & Rectangle", "Round / Square"


def design_of(title: str) -> str | None:
    """The design a product title names, as words in title case ("Agate Green"), or None when it
    names none (pure)."""
    t = _COUNT.sub(" ", title or "").strip()
    if not t or NO_DESIGN.search(t):
        return None
    head, *rest = _DASH.split(t)
    # The first part after a dash that still names something; else the title before the dash.
    name = next((n for n in (*map(_clean, rest), _clean(head)) if n), "")
    if not re.search(r"[a-z]", name, re.I):  # a bulk order ("4 tablecloth, 20 napkin") names none
        return None
    return " ".join(w[:1].upper() + w[1:].lower() for w in name.split())


def _clean(part: str) -> str:
    """One part of a title without what follows " With " and without product, shape and finish
    words. An "&" between two shapes goes with them; one between two colours stays ("Dark Blue &
    White")."""
    name = _WITH.split(part, maxsplit=1)[0]
    name = _WORDS.sub(" ", _AND.sub(" & ", _STRIPED.sub("stripe", name)))
    return " ".join(_JOINERS.sub(" & ", f" {name} ").split()).strip(" &,")


def matching(snap: Snapshot, w: Window, family: Callable[[str, str], str]) -> dict[str, Any]:
    """Orders in the window holding two or more products of one design, and the designs bought
    that way most (pure). `family` gives a product's family from its title and product type."""
    keep = {o.id for o in live(snap.orders, w)}
    # per order: design -> product key -> (family, cents); two lines of one product are one product
    orders: dict[int, dict[str, dict[str, list[Any]]]] = defaultdict(lambda: defaultdict(dict))
    products: dict[int, set[str]] = defaultdict(set)
    lines = named = 0
    names: dict[str, str | None] = {}  # each title read once (about 1,100 titles in 16,000 lines)
    for ln in snap.lines:
        if ln.order_id not in keep:
            continue
        key = product_key(ln)
        products[ln.order_id].add(key)
        lines += 1
        if ln.title not in names:
            names[ln.title] = design_of(ln.title)
        design = names[ln.title]
        if design is None:
            continue
        named += 1
        cents = round(ln.quantity * ln.unit_price * 100)
        item = orders[ln.order_id][design].setdefault(key, [family(ln.title, ln.product_type), 0])
        item[1] += cents
    multi = sum(1 for keys in products.values() if len(keys) > 1)
    per_design: dict[str, dict[str, Any]] = {}
    matched = set()
    for oid, designs in orders.items():
        for design, items in designs.items():
            if len(items) < 2:
                continue
            matched.add(oid)
            row = per_design.setdefault(design, {"orders": 0, "cents": 0, "combos": Counter()})
            row["orders"] += 1
            row["cents"] += sum(c for _, c in items.values())
            row["combos"][_combo([f for f, _ in items.values()])] += 1
    rows = sorted(
        (_row(d, r) for d, r in per_design.items()),
        key=lambda r: (-r["orders"], -r["revenue"], r["design"]),
    )
    return {
        "orders": len(keep),
        "multi_product_orders": multi,
        "matching_orders": len(matched),
        "matching_share": rate(len(matched), multi, 1),
        "named_share": rate(named, lines, 1),
        "design_count": len(rows),
        "rows": rows[:LIST_LIMIT],
    }


def _combo(families: list[str]) -> str:
    """The families of one order's matching products, as text: "Pillow covers + Quilts",
    "Tablecloths ×2"."""
    counts = Counter(families)
    return " + ".join(f"{f} ×{n}" if n > 1 else f for f, n in sorted(counts.items()))


def _row(design: str, r: dict[str, Any]) -> dict[str, Any]:
    combo, combo_orders = min(r["combos"].items(), key=lambda kv: (-kv[1], kv[0]))
    return {
        "design": design,
        "orders": r["orders"],
        "combo": combo,
        "combo_orders": combo_orders,
        "revenue": r["cents"] / 100,
    }

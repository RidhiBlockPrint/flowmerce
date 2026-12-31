"""Action plan > "Do these first": which findings come first, and what they can really bring (owner,
31 Dec 2026: "priority wise, based on most impact, real suggestions, not generic"). Pure, no I/O.

`finish` takes every finding of the CRO checks and returns them in the order to do them:
  1. Honest money. Only extra sales count: a "send more traffic" card used to show what its visits
     already bring in, so it carries no money now. A fix is counted as closing half of its gap;
     the checks that already count a part (HALF_ALREADY) are left alone.
  2. Proof. The gap is compared with what chance alone does to a page with so few visits: 'strong',
     'some' or 'weak'. Checks without visits to compare use the smallest numbers they ask for.
  3. One problem, one card. When a collection page ("/collections/quilts") and its product pages
     sell badly, the products join the collection's card (`part_of`); a product found both by its
     landing page and by its product views is one card too.
  4. `top` marks what may stand under "Do these first": extra sales, some proof, in season, and a
     problem of its own. The page shows the first TOP_CARDS open ones.
  5. `place` is the part of the website the fix belongs to, one of six (owner, after the manager's
     yes): home, category, product, checkout, search or store. A kind nobody placed is 'store'.

Error strategy: nothing fails here; a card without a figure keeps its place after the ones with one.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from typing import Any

TOP_MIN = 100.0  # extra sales in 28 days: less than this is not a first thing to do
STRONG, SOME = 3.0, 2.0  # standard errors: chance alone gives 1 in 700 and 1 in 40
MIN_EXPECTED = 5.0  # orders (or steps) the usual rate would give; under this nothing is proven
PROMOTE = {"landing_promote", "source_promote", "ads_page_scale"}
HALF_ALREADY = {"search_clicks", "free_shipping"}
STEADY = {"search_none", "search_clicks", "free_shipping", "discount_rise"}  # own minimum counts
NOT_AN_ACTION = {"cvr_drop"}  # "the store sells less": the other cards say where
NOT_SALES = {"discount_rise"}  # its money is discount given away, not sales
PRIORITY = {"High": 0, "Medium": 1, "Low": 2}


def proof(sample: tuple[int, float, float, int | None] | None) -> str:
    """How sure a gap is: `sample` is (visits, rate seen in %, usual rate in %, visits behind the
    usual rate; None = many)."""
    if not sample:
        return "weak"
    n, seen, usual, behind = sample
    if n <= 0 or usual <= 0 or n * usual / 100 < MIN_EXPECTED:
        return "weak"
    a, b = (min(max(x, 0.0), 100.0) / 100 for x in (seen, usual))  # a step can pass 100%
    if behind:
        both = (a * n + b * behind) / (n + behind)
        error = math.sqrt(both * (1 - both) * (1 / n + 1 / behind))
    else:
        error = math.sqrt(b * (1 - b) / n)
    far = (b - a) / error if error else 0.0
    return "strong" if far >= STRONG else "some" if far >= SOME else "weak"


def _honest(r: dict[str, Any]) -> dict[str, Any]:
    """The card with only its likely extra sales, and its proof."""
    out = {**r}
    sample = out.pop("sample", None)
    kind = r["kind"]
    if kind in PROMOTE:
        note = "These visits already bring their sales in, so no extra sales are counted."
        out.update(
            impact=None, impact_formula="", evidence_list=[*r["evidence_list"], note], proof=None
        )
        return out
    if r["impact"] is None:
        out["proof"] = None
        return out
    out["proof"] = proof(sample) if sample else "some" if kind in STEADY else "weak"
    if kind not in HALF_ALREADY:
        out["impact"] = round(r["impact"] / 2, 2)
        out["impact_formula"] = (
            f"{r['impact_formula']} × half, as a fix rarely closes the whole gap"
        )
    return out


def slug(name: str) -> str:
    """A product name as its address: 'Garnet Red Square & Rectangle' -> 'garnet-red-square-...'."""
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def product_kind(path: str) -> str:
    """What a collection page sells, as in a product's address: '/collections/table-runners' ->
    'table-runner'; '' for a page that is not named after a kind of product."""
    found = re.fullmatch(r"/collections/([a-z0-9-]+)s", path)
    return _single(found[1]) if found else ""


def is_kind(product: str, kind: str) -> bool:
    """Whether a product's address names that kind: 'blue-table-runner', 'set-of-6-napkins'."""
    return bool(kind) and f"-{kind}-" in f"-{_single(product)}-"


def _single(words: str) -> str:
    return "-".join(w.removesuffix("s") for w in words.split("-"))


def _product_slug(r: dict[str, Any]) -> str:
    if r["kind"] == "product_leaky":
        return str(r.get("handle") or slug(str(r["segment"]).removeprefix("Product · ")))
    path = str(r.get("page_path") or "")
    return path.rsplit("/", 1)[-1] if "/products/" in path else ""


PLACES = ("home", "category", "product", "checkout", "search", "store")
_KIND_PLACE = {
    "product_leaky": "product",
    "refunds": "product",
    "bundle": "product",
    "funnel_step": "checkout",
    "payment_method": "checkout",
    "free_shipping": "checkout",
    "search_none": "search",
    "search_clicks": "search",
}
_KEY_PLACE = {  # the older checks share one kind; page_speed names its page type
    "product_gap": "product",
    "product_decline": "product",
    "funnel": "checkout",
    "page_speed:home": "home",
    "page_speed:collection": "category",
    "page_speed:product": "product",
    "page_speed:cart": "checkout",
    "page_speed:checkout": "checkout",
    "page_speed:search": "search",
    "playbook:review_": "product",
    "playbook:delivery_date": "product",
    "playbook:installments": "product",
    "playbook:giftable": "product",
    "playbook:gift_threshold": "checkout",
}
# A Shopify market's language folder: '/en-ca/collections/x' is '/collections/x', '/en-ca' the home.
_MARKET = re.compile(r"^/[a-z]{2}(?:-[a-z]{2})?(?=/|$)")


def _page_place(path: str) -> str:
    """The part of the website of one page; '' without a page. '/collections/x/products/y' is a
    product page."""
    if not path:
        return ""
    path = _MARKET.sub("", path.lower()) or "/"
    if path == "/":
        return "home"
    if "/products/" in path:
        return "product"
    first = path.strip("/").split("/")[0]
    return {
        "collections": "category",
        "products": "category",
        "cart": "checkout",
        "checkout": "checkout",
        "checkouts": "checkout",
        "search": "search",
    }.get(first, "store")


def place(r: dict[str, Any]) -> str:
    """The part of the website a card's fix belongs to (one of PLACES)."""
    found = _KIND_PLACE.get(r["kind"]) or _page_place(str(r.get("page_path") or ""))
    if found:
        return found
    key = str(r["key"]).lower()
    return next((p for k, p in _KEY_PLACE.items() if key.startswith(k)), "store")


def _join(recs: list[dict[str, Any]]) -> None:
    """Give a card that is part of another card's problem its `part_of`. The collection's card adds
    the money of its product pages that have proof (their visits are others than its own)."""
    fixes = ("landing_fix", "ads_page_fix")
    products = [r for r in recs if r["kind"] in (*fixes, "landing_bounce", "product_leaky")]
    # the biggest collection first: a product that fits two joins one, so its money counts once
    groups = [r for r in recs if r["kind"] == "landing_fix" and r["proof"] != "weak"]
    for c in sorted(groups, key=lambda r: -(r["impact"] or 0)):
        kind = product_kind(str(c["page_path"]))
        word = kind.replace("-", " ")
        mine = [r for r in products if not r["part_of"] and is_kind(_product_slug(r), kind)]
        if not mine:
            continue
        for r in mine:
            r["part_of"] = c["key"]
        more = [r for r in mine if r["kind"] in fixes and r["proof"] != "weak"]
        c["impact"] = round(c["impact"] + sum(r["impact"] for r in more), 2)
        if more:
            c["impact_formula"] += f"; and the same for {len(more)} {word} page" + (
                "s" if len(more) > 1 else ""
            )
        name = str(c["page_path"]).rsplit("/", 1)[-1].replace("-", " ")
        c["title"] = f"Fix how we sell {name}"
        names = ", ".join(dict.fromkeys(_product_slug(r).replace("-", " ") for r in mine))
        c["evidence_list"] = [*c["evidence_list"], f"Same problem on: {names}"]
    pages = {_product_slug(r): r for r in products if r["kind"] != "product_leaky"}
    pages.pop("", None)
    for r in products:
        page = pages.get(_product_slug(r)) if r["kind"] == "product_leaky" else None
        if page is None or r.get("part_of") or page.get("part_of"):
            continue
        # the same lost orders seen twice: the surer card stays, then the bigger one
        first, second = sorted(
            (r, page), key=lambda x: (_SURE.get(x["proof"], 3), -(x["impact"] or 0))
        )
        second["part_of"] = first["key"]


_SURE = {"strong": 0, "some": 1, "weak": 2}


def finish(
    recs: list[dict[str, Any]], season_over: Callable[[str], bool] = lambda _: False
) -> list[dict[str, Any]]:
    """Every card with its honest money, `proof`, `part_of`, `top` and rank, in the order to do
    them. `season_over(words)` says whether a page is about a season that has passed."""
    out: list[dict[str, Any]] = [
        {**_honest(r), "part_of": None, "season_over": False, "place": place(r)} for r in recs
    ]
    for r in out:
        page = _product_slug(r) or str(r.get("page_path") or "").rsplit("/", 1)[-1]
        r["season_over"] = bool(page) and season_over(page.replace("-", " "))
    _join(out)
    steps: set[str] = set()  # devices whose broken step is a first thing itself
    for r in sorted(out, key=lambda r: r["kind"] != "funnel_step"):
        r["top"] = (
            (r["impact"] or 0) >= TOP_MIN
            and r["proof"] in ("strong", "some")
            and not r["part_of"]
            and not r["season_over"]
            and r["kind"] not in NOT_AN_ACTION | NOT_SALES
            # the step that breaks on this device says it better than "this device sells less"
            and not (r["kind"] == "device_gap" and r["key"].split(":")[1].lower() in steps)
        )
        if r["kind"] == "funnel_step" and r["top"]:
            steps.add(r["key"].split(":")[1].lower())
    out.sort(
        key=lambda r: (
            r["part_of"] is not None,
            r["kind"] == "playbook",
            not r["top"],
            r["impact"] is None,
            r["season_over"],
            r["proof"] == "weak",
            -(r["impact"] or 0),
            PRIORITY.get(r["priority"], 3),
        )
    )
    return [{**r, "rank": i} for i, r in enumerate(out, 1)]

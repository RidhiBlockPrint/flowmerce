"""Less hand review: a free rule check on Claude's product tags, and confirming many at once.

Shopify already says what most products are: the product type ("Tablecloth", "Pillow Cover") or
the title ("… Round Tablecloth", "Christmas Stocking"). When Claude's category agrees with that, and
its season agrees where the title names one (Christmas, stocking, ornament, tree skirt), nobody
needs to look: the product is confirmed. Only disagreements, and products the rules cannot place,
stay in "To review". Print and colour have no rule; they ride on the same confirmation.

The rules are plain keyword lists, checked against the product type first and then the title,
first match wins. They were written from Ridhi's catalogue (Nov 2026); a product they do not
recognise is simply left for a person, never confirmed on a guess.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from . import newdb, products
from .config import store_for

# Order matters: the first rule whose keyword appears wins ("tree skirt" before apparel,
# "kitchen towel" before bath "towel", "tissue box cover" before nothing else needs it).
CATEGORY_RULES: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("accessories", (
        "tree skirt", "stocking", "ornament", "tissue box", "cosmetic bag", "tote", "handbag",
        "bottle holder", "pouch", "sticky note", "desk organizer", "picture frame", "lampshade",
    )),
    ("quilts", ("quilt", "dohar", "comforter", "coverlet")),
    ("table_linen", (
        "tablecloth", "table cloth", "table runner", "runner", "napkin", "placemat", "place mat",
        "coaster", "table mat",
    )),
    ("kitchen_linen", (
        "apron", "kitchen towel", "tea towel", "dish cloth", "dish towel", "oven mitt",
        "pot holder",
    )),
    ("cushion_covers", ("pillow", "cushion", "sham")),
    ("curtains", ("curtain", "drape")),
    ("bedding", ("bedsheet", "bed sheet", "duvet", "bedspread", "bed cover", "fitted sheet")),
    ("bath", ("bath towel", "bath mat", "bathrobe", "towel")),
    ("apparel", ("kurta", "dress", "shirt", "kaftan", "pyjama", "pajama")),
)
HOLIDAY_WORDS: tuple[str, ...] = (
    "christmas", "xmas", "santa", "tree skirt", "stocking", "ornament", "holiday",
)
CHUNK = 100  # ids per bulk update, to keep the request URL short


def _has(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}s?\b", text) is not None


def rule_category(product: dict[str, Any]) -> str | None:
    """The category the product type or title points to, or None when no rule knows it."""
    for text in (product.get("product_type"), product.get("title")):
        low = str(text or "").lower()
        if not low.strip():
            continue
        for category, words in CATEGORY_RULES:
            if any(_has(low, w) for w in words):
                return category
    return None


def rule_season(product: dict[str, Any]) -> str | None:
    """'holiday' when the title or type names a holiday item, else None (no opinion)."""
    low = f"{product.get('product_type') or ''} {product.get('title') or ''}".lower()
    return "holiday" if any(_has(low, w) for w in HOLIDAY_WORDS) else None


def check(product: dict[str, Any]) -> dict[str, Any]:
    """What the rules say about one product and whether Claude's tags agree.

    `ok` is True only when a rule knows the category, Claude chose the same one (and it is not
    'other'), and the season agrees wherever the rules have an opinion on it.
    """
    category = rule_category(product)
    season = rule_season(product)
    reasons: list[str] = []
    if category is None:
        reasons.append("no rule for this product type")
    elif product.get("category") != category:
        reasons.append(f"category: rules say {category}")
    if season is not None and product.get("season_fit") != season:
        reasons.append(f"season: rules say {season}")
    if product.get("category") in (None, "", "other"):
        reasons.append("category is other")
    return {"category": category, "season": season, "ok": not reasons, "reasons": reasons}


def _confirm(brand: str, table: str, key: str, ids: list[str]) -> None:
    """Set confirmed=true on Claude's unconfirmed rows among `ids`, CHUNK at a time."""
    c = products.client()
    if products.new_db():
        if table == "ad_tag":
            newdb.confirm_ad_tags(brand, ids, c)
        else:
            newdb.update_product_tags(brand, ids, {"confirmed": True}, c, only_unconfirmed_ai=True)
        return
    store = store_for(brand)
    for i in range(0, len(ids), CHUNK):
        part = ",".join(ids[i : i + CHUNK])
        c.update(
            table,
            [("store", f"eq.{store}"), (key, f"in.({part})"), ("source", "eq.ai"),
             ("confirmed", "eq.false")],
            {"confirmed": True},
        )


def auto_confirm(brand: str) -> dict[str, Any]:
    """Confirm every product Claude tagged whose tags the rules agree with."""
    store_for(brand)
    products.require_live("Checking tags")
    rows = products.listing(brand)
    todo = [p for p in rows if p.get("source") == "ai" and not p.get("confirmed")]
    good = [str(p["handle"]) for p in todo if check(p)["ok"]]
    _confirm(brand, "product", "handle", good)
    return {"brand": brand, "checked": len(todo), "confirmed": len(good),
            "needReview": len(todo) - len(good), "at": datetime.now(UTC).isoformat()}


_HANDLE = re.compile(r"^[a-z0-9][a-z0-9\-]*$")
_AD_ID = re.compile(r"^[0-9A-Za-z_\-]+$")
MAX_IDS = 1000


def _ids(values: Any, pattern: re.Pattern[str], what: str) -> list[str]:
    if not isinstance(values, list) or not values:
        raise ValueError(f"Send a list of {what}.")
    if len(values) > MAX_IDS:
        raise ValueError(f"At most {MAX_IDS} {what} at once.")
    out = [str(v).strip() for v in values]
    bad = [v for v in out if not pattern.match(v)]
    if bad:
        raise ValueError(f"Not a valid {what[:-1]}: {bad[0]!r}.")
    return list(dict.fromkeys(out))


def confirm_products(brand: str, handles: Any) -> dict[str, Any]:
    """Confirm Claude's tags on these products as they are (the "Confirm all shown" button)."""
    store_for(brand)
    products.require_live("Confirming tags")
    ids = _ids(handles, _HANDLE, "handles")
    _confirm(brand, "product", "handle", ids)
    return {"brand": brand, "confirmed": len(ids)}


def confirm_ads(brand: str, ad_ids: Any) -> dict[str, Any]:
    """Confirm Claude's tags on these ads as they are."""
    store_for(brand)
    products.require_live("Confirming tags")
    ids = _ids(ad_ids, _AD_ID, "ad ids")
    _confirm(brand, "ad_tag", "ad_id", ids)
    return {"brand": brand, "confirmed": len(ids)}


def apply_rules(brand: str) -> dict[str, Any]:
    """Where the rules know the category and Claude chose another, take the rules' answer.

    A person pressed the button, so these become hand-set ("manual") and confirmed. Products
    the rules cannot place are left alone, for a person to look at.
    """
    store = store_for(brand)
    products.require_live("Applying the rules")
    rows = products.listing(brand)
    groups: dict[tuple[str, str | None], list[str]] = {}
    for p in rows:
        if p.get("source") != "ai" or p.get("confirmed"):
            continue
        verdict = check(p)
        if verdict["ok"] or verdict["category"] is None:
            continue
        groups.setdefault((verdict["category"], verdict["season"]), []).append(str(p["handle"]))
    c = products.client()
    changed = 0
    stamp = datetime.now(UTC).isoformat()
    for (category, season), handles in groups.items():
        values: dict[str, Any] = {"category": category, "confirmed": True, "source": "manual",
                                  "tagged_at": stamp}
        if season is not None:
            values["season_fit"] = season
        if products.new_db():
            newdb.update_product_tags(brand, handles, values, c, only_unconfirmed_ai=True)
            changed += len(handles)
            continue
        for i in range(0, len(handles), CHUNK):
            part = ",".join(handles[i : i + CHUNK])
            c.update("product", [("store", f"eq.{store}"), ("handle", f"in.({part})"),
                                 ("source", "eq.ai"), ("confirmed", "eq.false")], values)
        changed += len(handles)
    return {"brand": brand, "changed": changed}

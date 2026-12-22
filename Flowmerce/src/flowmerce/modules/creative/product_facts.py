"""Creative Strategist > To make: what a designer needs to know about the product of a brief: price,
sizes, up to 6 store photos and how many were sold (Creative redesign step 4, part B, owner 22 Dec
2026; behind CREATIVE_FOOTAGE; docs/plans/creative-material.md).

Price, sizes and photos are read from Shopify (read-only) for one product, when a person chooses it
or presses Read again, and kept in creative_product.facts with their date. Units come from the Sync
job's orders, over the last 90 days on the store's own days; test, cancelled, fully refunded and
re-shipped orders do not count, as on Instagram's best-sellers. Designers may see a price and the
units sold (owner's decision 3); no spend and no revenue is read here.

Errors:
- loudly to the person: a product that cannot be read from Shopify, or facts that cannot be kept
  (before new-database-sql/creative_footage.sql has run the message names it);
- quietly, logged: units sold or the kept facts when a brief opens; the brief shows without them.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import products
from .config import store_for
from .versions import NotReadyError

log = logging.getLogger(__name__)

SOLD_DAYS: Final = 90
PHOTOS: Final = 6
SIZES: Final = 20
FOUND: Final = 15
MISSING = "Material cannot be kept until new-database-sql/creative_footage.sql is run in Supabase."
NO_SIZE = "default title"  # Shopify's name for the one variant of a product without choices

Row = dict[str, Any]


# ------------------------------------------------------------------------------- one product
def search(brand: str, words: str) -> list[Row]:
    """Active products whose title has these words, for the brief's product box."""
    text = re.sub(r"[%*_\\]", " ", words).strip()
    if len(text) < 2:
        return []
    rows = products.client().select(
        "product",
        [
            ("select", "handle,title,image_url"),
            ("store", f"eq.{store_for(brand)}"),
            ("active", "eq.true"),
            ("title", f"ilike.*{'*'.join(text.split())}*"),
            ("order", "title.asc"),
        ],
        limit=FOUND,
    )
    return [
        {"handle": r["handle"], "title": r["title"], "picture": r["image_url"]} for r in rows.rows
    ]


def _product(brand: str, handle: str) -> Row | None:
    params = [("select", "*"), ("store", f"eq.{store_for(brand)}"), ("handle", f"eq.{handle}")]
    found = products.client().select("product", params, limit=1).rows
    return dict(found[0]) if found else None


def read(brand: str, handle: str) -> Row:
    """Read one product's price, sizes and photos from Shopify and keep them. Returns its title."""
    from ..seo.config import config as seo_config
    from ..seo.integrations import shopify

    product = _product(brand, handle)
    if product is None:
        raise products.NotFoundError("That product is not in the store's list: search again.")
    if "facts" not in product:
        raise NotReadyError(MISSING)
    b = seo_config.brands.get(brand)
    if b is None or not shopify.configured(b):
        raise products.NotConfiguredError(f"Shopify is not connected for {brand}.")
    try:
        found = shopify.product_details(b, handle)
    except RuntimeError as e:
        raise HttpError(
            502, f"Shopify did not give {product['title']}: {str(e)[:200]}", "shopify_failed"
        ) from None
    if found is None:
        raise products.NotFoundError(f"{product['title']} is no longer in the store.")
    values = {"facts": facts(found), "facts_at": datetime.now(UTC).isoformat()}
    where = [("store", f"eq.{store_for(brand)}"), ("handle", f"eq.{handle}")]
    products.client().update("product", where, values)
    return product


# -------------------------------------------------------------------------- Shopify's answer
def facts(found: Mapping[str, Any]) -> Row:
    """What is kept of a Shopify product. Prices are whole cents."""
    listed = sizes(found["variants"])
    return {
        "id": found["id"],
        "currency": found["currency"],
        "priceFrom": cents(found["priceFrom"]),
        "priceTo": cents(found["priceTo"]),
        "sizes": listed[:SIZES],
        "moreSizes": found["more"] or len(listed) > SIZES,
        "photos": found["photos"][:PHOTOS],
    }


def cents(amount: Any) -> int:
    return int((Decimal(str(amount)) * 100).quantize(Decimal(1), ROUND_HALF_UP))


def sizes(variants: Iterable[Mapping[str, Any]]) -> list[Row]:
    """Each size once with its lowest price, in the store's order. A product without a size choice
    lists its variants as they are named."""
    lowest: dict[str, int] = {}
    for v in variants:
        size = next((o["value"] for o in v["options"] if "size" in o["name"].lower()), v["title"])
        if size.lower() != NO_SIZE:
            lowest[size] = min(cents(v["price"]), lowest.get(size, cents(v["price"])))
    return [{"size": s, "price": p} for s, p in lowest.items()]


# --------------------------------------------------------------------------------- units sold
def first_day(now: datetime, zone: str) -> datetime:
    """The start of the first of the last 90 store days, today counted as the last."""
    local = now.astimezone(ZoneInfo(zone))
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight - timedelta(days=SOLD_DAYS - 1)


def units(lines: Iterable[Mapping[str, Any]], now: datetime) -> int:
    """The quantity ordered in the last 90 store days; the reader left out test, cancelled and
    re-shipped orders."""
    total = 0
    for line in lines:
        order = line["shop_order"]
        at = datetime.fromisoformat(str(order["src_created_at"]).replace("Z", "+00:00"))
        refunded = str(order.get("financial_status") or "").lower() == "refunded"
        if not refunded and at >= first_day(now, str(order["store"]["timezone"])):
            total += max(int(line.get("quantity") or 0), 0)
    return total


def _sold(product_id: str, now: datetime) -> int:
    from .service import select_all

    since = (now - timedelta(days=SOLD_DAYS + 1)).isoformat()  # a day more: zones differ
    lines = select_all(
        products.client(),
        "order_line",
        [
            (
                "select",
                "quantity,shop_order!inner(src_created_at,financial_status,store(timezone))",
            ),
            ("product_external_id", f"eq.{product_id}"),
            ("shop_order.is_test", "not.is.true"),
            ("shop_order.is_reship", "not.is.true"),
            ("shop_order.cancelled_at", "is.null"),
            ("shop_order.src_created_at", f"gte.{since}"),
        ],
        "id.asc",
    )
    return units(lines, now)


# ---------------------------------------------------------------------------- shown on a brief
def of_brief(brand: str, handle: str | None) -> Row | None:
    """The product as a brief shows it; None when none is chosen or it cannot be read."""
    if not handle:
        return None
    try:
        product = _product(brand, handle)
    except SupabaseError as e:
        log.warning("Creative %s: product %s of a brief not read (%s)", brand, handle, e.state)
        return None
    if product is None:
        return None
    known = product.get("facts") or {}
    picture = product.get("image_url")
    return {
        "handle": handle,
        "title": product["title"],
        "page": product.get("url"),
        "currency": known.get("currency"),
        "priceFrom": known.get("priceFrom"),
        "priceTo": known.get("priceTo"),
        "sizes": known.get("sizes") or [],
        "moreSizes": bool(known.get("moreSizes")),
        "photos": known.get("photos") or ([picture] if picture else []),
        "readAt": product.get("facts_at"),
        "sold": _sold_quietly(brand, handle, known.get("id")),
        "soldDays": SOLD_DAYS,
    }


def _sold_quietly(brand: str, handle: str, product_id: str | None) -> int | None:
    if not product_id:
        return None
    try:
        return _sold(product_id, datetime.now(UTC))
    except SupabaseError as e:
        log.warning("Creative %s: units sold of %s not read (%s)", brand, handle, e.state)
        return None

"""Product context: each store's Shopify products and what they look like.

Products are read from Shopify with SEO & Blog's Shopify connection (the same store credentials,
read-only) and kept in creative.product. Print, color, category and season fit are suggested by
Claude (see tagging.py) and confirmed or corrected by a person here. A sync refreshes only the
Shopify fields, so tags survive it; products Shopify no longer lists are marked inactive, not
deleted.

The same sync reads the store's collections (creative.collection, with the handles of their
products), because most ads link to a collection page rather than to one product.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from . import newdb, taxonomy
from .config import creative_client, creative_config, is_new_db, store_for


class NotFoundError(LookupError):
    """The product or ad does not exist for this store (becomes HTTP 404)."""


class NotConfiguredError(RuntimeError):
    """A connection this action needs is not set up (becomes HTTP 412)."""


def require_live(what: str) -> None:
    """Refuse a write while the page shows sample data (no ad account connected)."""
    if creative_config().demo:
        raise NotConfiguredError(
            f"{what} needs a connected ad account; the Creative page is showing sample data."
        )


def client() -> Any:
    """The Supabase client for schema `creative` (tests swap in a fake with the same methods)."""
    return creative_client()


def new_db() -> bool:
    """Whether Creative's client talks to the new database (see newdb.py)."""
    return is_new_db(client())


def sync(brand: str) -> dict[str, Any]:
    """Read the store's active Shopify products into creative.product."""
    from ..seo.config import config as seo_config
    from ..seo.integrations import shopify

    store = store_for(brand)
    require_live("Reading products")
    if new_db():  # the shared Shopify sync keeps the catalogue there; nothing to copy
        return newdb.product_counts(brand, client())
    b = seo_config.brands.get(brand)
    if b is None or not shopify.configured(b):
        raise NotConfiguredError(
            f"Shopify is not set up for {brand}. Add its shop and Admin API token to .env "
            "(the same ones SEO & Blog uses)."
        )
    listing = shopify.list_products(b)
    stamp = datetime.now(UTC).isoformat()
    rows = [
        {
            "store": store,
            "handle": str(p["handle"]).lower(),
            "title": str(p.get("title") or ""),
            "product_type": str(p.get("type") or ""),
            "image_url": p.get("image") or None,
            "url": p.get("url") or None,
            "active": True,
            "synced_at": stamp,
        }
        for p in listing
        if p.get("handle")
    ]
    c = client()
    for i in range(0, len(rows), 500):
        c.upsert("product", rows[i : i + 500], on_conflict="store,handle")
    c.update("product", [("store", f"eq.{store}"), ("synced_at", f"lt.{stamp}")], {"active": False})
    out: dict[str, Any] = {
        "brand": brand,
        "products": len(rows),
        "truncated": bool(getattr(listing, "truncated", False)),
    }
    try:
        out["collections"] = sync_collections(store, read_collections(b))
    except Exception as exc:  # noqa: BLE001 - products are saved; collections are told apart
        out["collections"] = 0
        out["collectionsError"] = f"Collections were not read: {str(exc)[:200]}"
    return out


# Shopify charges a query by what it may return: 5 collections x 150 products stays under the
# 1,000-point limit of one request.
COLLECTIONS_QUERY = """query($after: String) {
  collections(first: 5, after: $after) {
    nodes { handle title products(first: 150) { nodes { handle } } }
    pageInfo { hasNextPage endCursor }
  }
}"""
MAX_COLLECTION_PAGES = 100  # 500 collections at most


def read_collections(b: Any) -> list[dict[str, Any]]:
    """The store's collections with their product handles (first 150 each), read-only."""
    from ..seo.integrations import shopify

    out: list[dict[str, Any]] = []
    after = None
    for _ in range(MAX_COLLECTION_PAGES):
        data = shopify._gql(b, COLLECTIONS_QUERY, {"after": after})["collections"]
        for node in data["nodes"]:
            handles = [
                str(p["handle"]).lower() for p in node["products"]["nodes"] if p.get("handle")
            ]
            out.append(
                {
                    "handle": str(node["handle"]).lower(),
                    "title": str(node.get("title") or ""),
                    "product_handles": handles,
                }
            )
        if not data["pageInfo"]["hasNextPage"]:
            break
        after = data["pageInfo"]["endCursor"]
    return out


def sync_collections(store: str, collections: list[dict[str, Any]]) -> int:
    """Save collections in creative.collection (replacing their product lists). Returns how many."""
    stamp = datetime.now(UTC).isoformat()
    rows = [{"store": store, **col, "synced_at": stamp} for col in collections if col.get("handle")]
    c = client()
    for i in range(0, len(rows), 200):
        c.upsert("collection", rows[i : i + 200], on_conflict="store,handle")
    return len(rows)


def collections(brand: str) -> dict[str, dict[str, Any]]:
    """The store's collections by handle (none in demo mode)."""
    if creative_config().demo:
        return {}
    if new_db():
        return newdb.collections(brand, client())
    from .service import select_all

    rows = select_all(
        client(), "collection", [("select", "*"), ("store", f"eq.{store_for(brand)}")], "handle.asc"
    )
    return {str(r["handle"]): r for r in rows}


def by_handle(brand: str) -> dict[str, dict[str, Any]]:
    """Every product of the store, by handle (active or not, since old ads link to old products)."""
    if new_db():
        return {str(r["handle"]): r for r in newdb.product_rows(brand, client())}
    from .service import select_all

    rows = select_all(
        client(), "product", [("select", "*"), ("store", f"eq.{store_for(brand)}")], "handle.asc"
    )
    return {str(r["handle"]): r for r in rows}


def listing(brand: str, include_inactive: bool = False) -> list[dict[str, Any]]:
    """Products for the Product context tab, by title (none in demo mode)."""
    if creative_config().demo:
        store_for(brand)
        return []
    if new_db():
        rows = newdb.product_rows(brand, client())
        if not include_inactive:
            rows = [r for r in rows if r["active"]]
        return sorted(rows, key=lambda r: (r["title"], r["handle"]))
    from .service import select_all

    params: list[tuple[str, str]] = [("select", "*"), ("store", f"eq.{store_for(brand)}")]
    if not include_inactive:
        params.append(("active", "eq.true"))
    return select_all(client(), "product", params, "title.asc,handle.asc")


def update(brand: str, handle: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Set attributes by hand, or confirm Claude's (`{"confirmed": true}`). Returns the product."""
    store = store_for(brand)
    require_live("Editing products")
    c = client()
    if new_db():
        return _update_new(brand, handle, fields, c)
    found = c.select(
        "product",
        [("select", "handle"), ("store", f"eq.{store}"), ("handle", f"eq.{handle}")],
        limit=1,
    ).rows
    if not found:
        raise NotFoundError(f"No product {handle!r} for {brand}.")
    changes = {
        k: taxonomy.check_value(k, str(v or ""), taxonomy.PRODUCT_FIELDS)
        for k, v in fields.items()
        if k != "confirmed"
    }
    if not changes and not fields.get("confirmed"):
        raise taxonomy.InvalidTagError(
            "Nothing to change: send attribute values or confirmed=true."
        )
    values: dict[str, Any] = {
        **changes,
        "confirmed": True,
        "tagged_at": datetime.now(UTC).isoformat(),
    }
    if changes:
        values["source"] = "manual"
    c.update("product", [("store", f"eq.{store}"), ("handle", f"eq.{handle}")], values)
    return dict(
        c.select(
            "product",
            [("select", "*"), ("store", f"eq.{store}"), ("handle", f"eq.{handle}")],
            limit=1,
        ).rows[0]
    )


def _values(fields: dict[str, Any]) -> dict[str, Any]:
    """The checked tag changes of an edit, with confirmed / source / tagged_at as `update` sets
    them. Raises InvalidTagError for a bad value or an empty edit."""
    changes = {
        k: taxonomy.check_value(k, str(v or ""), taxonomy.PRODUCT_FIELDS)
        for k, v in fields.items()
        if k != "confirmed"
    }
    if not changes and not fields.get("confirmed"):
        raise taxonomy.InvalidTagError(
            "Nothing to change: send attribute values or confirmed=true."
        )
    values: dict[str, Any] = {
        **changes,
        "confirmed": True,
        "tagged_at": datetime.now(UTC).isoformat(),
    }
    if changes:
        values["source"] = "manual"
    return values


def _update_new(brand: str, handle: str, fields: dict[str, Any], c: Any) -> dict[str, Any]:
    """`update` on the new database: the product is the shared one, its tags Flowmerce's row
    (created on the first edit; a product confirmed before Claude tagged it counts as manual)."""
    found = by_handle(brand).get(handle)
    if found is None:
        raise NotFoundError(f"No product {handle!r} for {brand}.")
    values = _values(fields)
    if not found.get("source"):
        values.setdefault("source", "manual")
    newdb.save_product_tag(brand, handle, values, c)
    return by_handle(brand)[handle]

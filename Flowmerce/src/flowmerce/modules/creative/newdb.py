"""Creative Strategist's own data on the new database (SHIPPING_SCHEMA=flowmerce).

On the old database Creative keeps its tables in schema `creative` (product, collection, ad_tag,
season, rule, concept, brief) and keys them by store code ('RBP') and Meta's ad ids. The new
database is laid out differently:

* The store's Shopify products and collections are the SHARED tables `product`, `collection` and
  `product_collection`, filled by the shared Shopify sync. Flowmerce only reads them.
* Flowmerce keeps its own judgement in `creative_product_tag` (how a product looks),
  `creative_ad_tag` (how an ad looks), `creative_season`, `creative_rule` and `creative_brief`
  (new-database-sql/main_catch_up.sql). Rows carry the store's uuid and workspace, and an ad tag
  points at `ads_ad.id` (a uuid), not at Meta's id.

This module translates both ways, so the rest of Creative keeps working with the old row shapes:
rows carry `store` (the code) and `ad_id` (Meta's id) exactly as before.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from ..ads.data import read_all, store_of
from .config import store_for

PRODUCT_COLUMNS = (
    "id,handle,title,product_type,featured_image_url,online_store_url,status,removed_at"
)
PRODUCT_TAG_FIELDS = ("print", "color", "category", "season_fit", "source", "confirmed", "note",
                      "model", "tagged_at")
AD_TAG_TABLE = "creative_ad_tag"
PRODUCT_TAG_TABLE = "creative_product_tag"
CHUNK = 100  # ids per filter, to keep the request URL short


def _ids(brand: str, c: Any) -> tuple[str, str]:
    """(store_id, workspace_id) of the brand's store."""
    row = store_of(brand, c)
    return str(row["id"]), str(row["workspace_id"])


def _chunks(values: list[str]) -> list[str]:
    return [",".join(values[i : i + CHUNK]) for i in range(0, len(values), CHUNK)]


# ------------------------------------------------------------------------------ products
def _shared_products(store_id: str, c: Any) -> list[dict[str, Any]]:
    return read_all(
        c,
        "product",
        [("select", PRODUCT_COLUMNS), ("store_id", f"eq.{store_id}"), ("order", "handle.asc")],
    )


def product_rows(brand: str, c: Any) -> list[dict[str, Any]]:
    """Every product of the store in the old creative.product shape: the shared product's facts
    with Flowmerce's tags laid over them (untagged products have source None)."""
    store = store_for(brand)
    store_id, _ = _ids(brand, c)
    tags = {
        str(t["handle"]): t
        for t in read_all(
            c,
            PRODUCT_TAG_TABLE,
            [("select", "*"), ("store_id", f"eq.{store_id}"), ("order", "handle.asc")],
        )
    }
    out: list[dict[str, Any]] = []
    for p in _shared_products(store_id, c):
        handle = str(p.get("handle") or "").lower()
        if not handle:
            continue
        tag = tags.get(handle, {})
        row: dict[str, Any] = {
            "store": store,
            "handle": handle,
            "title": str(p.get("title") or ""),
            "product_type": str(p.get("product_type") or ""),
            "image_url": p.get("featured_image_url") or None,
            "url": p.get("online_store_url") or None,
            "active": str(p.get("status") or "") == "active" and not p.get("removed_at"),
            "confirmed": False,
            "note": "",
            "model": "",
        }
        for field in PRODUCT_TAG_FIELDS:
            if field in tag:
                row[field] = tag[field]
        row.setdefault("source", None)
        out.append(row)
    return out


def save_product_tag(brand: str, handle: str, values: dict[str, Any], c: Any) -> None:
    """Add or change Flowmerce's tags of one product."""
    store_id, workspace_id = _ids(brand, c)
    row = {"workspace_id": workspace_id, "store_id": store_id, "handle": handle, **values}
    c.upsert(PRODUCT_TAG_TABLE, [row], on_conflict="store_id,handle")


def update_product_tags(
    brand: str,
    handles: list[str],
    values: dict[str, Any],
    c: Any,
    only_unconfirmed_ai: bool = False,
) -> None:
    """Change the tags of products that already have a tag row (bulk confirm / apply rules)."""
    store_id, _ = _ids(brand, c)
    for part in _chunks(handles):
        filters = [("store_id", f"eq.{store_id}"), ("handle", f"in.({part})")]
        if only_unconfirmed_ai:
            filters += [("source", "eq.ai"), ("confirmed", "eq.false")]
        c.update(PRODUCT_TAG_TABLE, filters, values)


def collections(brand: str, c: Any) -> dict[str, dict[str, Any]]:
    """The store's collections by handle, each with its product handles (old creative.collection
    shape), from the shared collection tables."""
    store_id, _ = _ids(brand, c)
    where = ("store_id", f"eq.{store_id}")
    cols = read_all(c, "collection", [("select", "id,handle,title"), where, ("order", "id.asc")])
    links = read_all(
        c,
        "product_collection",
        [
            ("select", "product_id,collection_id"),
            where,
            ("order", "collection_id.asc,product_id.asc"),
        ],
    )
    handle_of = {
        str(p["id"]): str(p.get("handle") or "").lower()
        for p in read_all(c, "product", [("select", "id,handle"), where, ("order", "id.asc")])
    }
    members: dict[str, list[str]] = {}
    for link in links:
        h = handle_of.get(str(link.get("product_id")))
        if h:
            members.setdefault(str(link.get("collection_id")), []).append(h)
    store = store_for(brand)
    out: dict[str, dict[str, Any]] = {}
    for col in cols:
        handle = str(col.get("handle") or "").lower()
        if handle:
            out[handle] = {
                "store": store,
                "handle": handle,
                "title": str(col.get("title") or ""),
                "product_handles": sorted(members.get(str(col["id"]), [])),
            }
    return out


def product_counts(brand: str, c: Any) -> dict[str, Any]:
    """What 'Read products' reports on the new database, where the shared sync keeps the
    catalogue: how many products and collections the store has."""
    rows = product_rows(brand, c)
    return {
        "brand": brand,
        "products": sum(1 for r in rows if r["active"]),
        "collections": len(collections(brand, c)),
        "truncated": False,
        "note": "The shared Shopify sync keeps products and collections up to date on this "
        "database; Flowmerce reads them.",
    }


# ------------------------------------------------------------------------------ ads
def _ad_rows(brand: str, c: Any) -> list[dict[str, Any]]:
    store_id, _ = _ids(brand, c)
    return read_all(
        c,
        "ads_ad",
        [
            (
                "select",
                "id,external_id,name,src_created_at,"
                "ads_creative(format,thumbnail_url,primary_text,headline,link_url)",
            ),
            ("store_id", f"eq.{store_id}"),
            ("platform", "eq.meta"),
            ("order", "id.asc"),
        ],
    )


def store_ads(brand: str, c: Any) -> dict[str, dict[str, Any]]:
    """The store's Meta ads in the old ads.ads shape (with their copy), by Meta's ad id."""
    out: dict[str, dict[str, Any]] = {}
    for a in _ad_rows(brand, c):
        ext = str(a.get("external_id") or "")
        if not ext:
            continue
        cr = a.get("ads_creative") or {}
        out[ext] = {
            "id": ext,
            "name": a.get("name") or "",
            "format": cr.get("format") or "",
            "thumbnail_url": cr.get("thumbnail_url"),
            "created_time": a.get("src_created_at"),
            "primary_text": cr.get("primary_text"),
            "headline": cr.get("headline"),
            "link_url": cr.get("link_url"),
        }
    return out


def _uuid_by_external(brand: str, c: Any) -> dict[str, str]:
    return {
        str(a["external_id"]): str(a["id"])
        for a in read_all(
            c,
            "ads_ad",
            [
                ("select", "id,external_id"),
                ("store_id", f"eq.{_ids(brand, c)[0]}"),
                ("order", "id.asc"),
            ],
        )
        if a.get("external_id")
    }


def ad_tags(brand: str, c: Any) -> dict[str, dict[str, Any]]:
    """Flowmerce's ad tags of the store in the old creative.ad_tag shape, by Meta's ad id."""
    store = store_for(brand)
    store_id, _ = _ids(brand, c)
    external_of = {v: k for k, v in _uuid_by_external(brand, c).items()}
    out: dict[str, dict[str, Any]] = {}
    for t in read_all(
        c, AD_TAG_TABLE, [("select", "*"), ("store_id", f"eq.{store_id}"), ("order", "ad_id.asc")]
    ):
        ext = external_of.get(str(t.get("ad_id")))
        if ext is None:
            continue
        row = {k: v for k, v in t.items() if k not in ("store_id", "workspace_id")}
        row.update(ad_id=ext, store=store)
        out[ext] = row
    return out


def _ad_uuid(brand: str, ad_id: str, c: Any) -> str:
    found = _uuid_by_external(brand, c).get(str(ad_id))
    if found is None:
        from .products import NotFoundError

        raise NotFoundError(f"No ad {ad_id!r} for {brand}.")
    return found


def save_ad_tag(brand: str, row: dict[str, Any], c: Any) -> None:
    """Add or replace one ad's tags (row in the old shape: ad_id = Meta's id, store = code)."""
    store_id, workspace_id = _ids(brand, c)
    new = {k: v for k, v in row.items() if k not in ("ad_id", "store")}
    new.update(ad_id=_ad_uuid(brand, str(row["ad_id"]), c), store_id=store_id,
               workspace_id=workspace_id)
    c.upsert(AD_TAG_TABLE, [new], on_conflict="ad_id")


def update_ad_tag(brand: str, ad_id: str, values: dict[str, Any], c: Any) -> None:
    """Change one ad's existing tags."""
    clean = {k: v for k, v in values.items() if k not in ("ad_id", "store")}
    c.update(AD_TAG_TABLE, [("ad_id", f"eq.{_ad_uuid(brand, ad_id, c)}")], clean)


def ad_tag(brand: str, ad_id: str, c: Any) -> dict[str, Any]:
    """One ad's tags in the old shape (after a save)."""
    found = ad_tags(brand, c).get(str(ad_id))
    if found is None:
        from .products import NotFoundError

        raise NotFoundError(f"No tags for ad {ad_id!r}.")
    return found


def confirm_ad_tags(brand: str, ad_ids: list[str], c: Any) -> None:
    """confirmed=true on Claude's unconfirmed tags of these ads (Meta's ids)."""
    store_id, _ = _ids(brand, c)
    uuid_of = _uuid_by_external(brand, c)
    uuids = [uuid_of[a] for a in ad_ids if a in uuid_of]
    for part in _chunks(uuids):
        c.update(
            AD_TAG_TABLE,
            [("store_id", f"eq.{store_id}"), ("ad_id", f"in.({part})"), ("source", "eq.ai"),
             ("confirmed", "eq.false")],
            {"confirmed": True},
        )


# ------------------------------------------------------------------------------ rules, seasons
def rule_rows(brand: str, c: Any) -> list[dict[str, Any]]:
    store_id, _ = _ids(brand, c)
    rows = c.select(
        "creative_rule", [("select", "*"), ("store_id", f"eq.{store_id}")], limit=1
    ).rows
    return [{**r, "store": store_for(brand)} for r in rows]


def season_rows(brand: str, c: Any) -> list[dict[str, Any]]:
    store_id, _ = _ids(brand, c)
    rows = c.select(
        "creative_season", [("select", "*"), ("store_id", f"eq.{store_id}")], limit=100
    ).rows
    return [{**r, "store": store_for(brand)} for r in rows]


def save_rule(brand: str, row: dict[str, Any], c: Any) -> None:
    store_id, workspace_id = _ids(brand, c)
    new = {k: v for k, v in row.items() if k != "store"}
    new.update(store_id=store_id, workspace_id=workspace_id)
    c.upsert("creative_rule", [new], on_conflict="store_id")


def save_seasons(brand: str, rows: list[dict[str, Any]], c: Any) -> None:
    store_id, workspace_id = _ids(brand, c)
    c.upsert(
        "creative_season",
        [
            {**{k: v for k, v in r.items() if k != "store"}, "store_id": store_id,
             "workspace_id": workspace_id}
            for r in rows
        ],
        on_conflict="store_id,season",
    )


# ------------------------------------------------------------------------------ designer briefs
def concept_row(brand: str, concept_id: str, c: Any) -> dict[str, Any]:
    """One saved concept of the store (flowmerce.creative_concept); NotFoundError otherwise."""
    from .products import NotFoundError

    store_id, _ = _ids(brand, c)
    rows = c.select(
        "creative_concept",
        [("select", "*"), ("id", f"eq.{concept_id}"), ("store_id", f"eq.{store_id}")],
        limit=1,
    ).rows
    if not rows:
        raise NotFoundError(f"No saved concept {concept_id} for {brand}.")
    return {**rows[0], "store": store_for(brand)}


def save_brief(brand: str, row: dict[str, Any], c: Any) -> dict[str, Any]:
    store_id, workspace_id = _ids(brand, c)
    return dict(
        c.insert_returning(
            "creative_brief", {**row, "store_id": store_id, "workspace_id": workspace_id}
        )
    )


def briefs(brand: str, concept_id: str, c: Any) -> list[dict[str, Any]]:
    store_id, _ = _ids(brand, c)
    return list(
        c.select(
            "creative_brief",
            [("select", "*"), ("concept_id", f"eq.{concept_id}"), ("store_id", f"eq.{store_id}"),
             ("order", "created_at.desc")],
            limit=50,
        ).rows
    )


def approve_brief(brand: str, brief_id: str, by: str, c: Any) -> dict[str, Any]:
    """Mark the store's draft brief approved; NotFoundError when it is not this store's."""
    from .products import NotFoundError

    store_id, _ = _ids(brand, c)
    where = [("id", f"eq.{brief_id}"), ("store_id", f"eq.{store_id}")]
    saved = c.update_returning(
        "creative_brief",
        where,
        {"status": "approved", "approved_by": by, "approved_at": datetime.now(UTC).isoformat()},
    )
    if not saved:
        raise NotFoundError(f"No brief {brief_id}.")
    return dict(saved[0])

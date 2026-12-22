"""Tagging: Claude suggests, a person corrects.

Ads get a hook type, the hook line as written, a visual style, print and color (creative.ad_tag);
products get print, color, category and season fit (creative.product). Every value comes from the
fixed vocabulary in taxonomy.py, which the JSON schema enforces and the answer is checked against.

Rules that keep the team in charge:
  * Claude only fills items that have no tags yet. With `retag` it may also replace its own earlier
    tags, but never ones a person set or confirmed.
  * While CREATIVE_TAG_DETAILS is on, one answer is saved for every copy of the creative
    (creative_groups.py), so Claude is asked once per creative and never overwrites a copy a person
    has settled; ads also get an offer and an audience.
  * A manual edit sets source = 'manual' and confirmed; Claude never touches that item again.

It reuses SEO & Blog's Claude connection and the shared daily Claude limit: every call is checked
against what is left of today's limit first and recorded with its cost under the kind
"creative_tagging". One small call per item, at low effort.
"""

from __future__ import annotations

import base64
import logging
import os
import re
import threading
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx

from ..seo.integrations import claude
from ..seo.services import ai_budget
from . import agent_budget, creative_groups, products, review, taxonomy
from .config import is_new_db, store_for, tag_details_on

log = logging.getLogger(__name__)

KIND = "creative_tagging"
# Tagging is classification (pick a print, a color, a hook type), so a small model does it well at a
# fraction of the cost (owner's choice, 2026-11-30: tagging every product and ad on Opus used the
# whole day's Claude limit). CREATIVE_TAGGING_MODEL overrides it; packs, briefs and variations keep
# CLAUDE_MODEL.
TAG_MODEL = (os.environ.get("CREATIVE_TAGGING_MODEL") or "claude-haiku-5-5").strip()
WORKERS = 3  # Claude calls at once; small enough to stay inside the API rate limits
MAX_BATCH = 50
# Until this moment Claude tagged ads on the new database without their picture and text, so many
# tags are "other". Claude's own, unconfirmed tags from before it can be made again (`retag_ads`).
SEES_ADS_SINCE = datetime(2026, 12, 2, 8, 9, tzinfo=UTC)
IMAGE_TIMEOUT = 15.0  # seconds
IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")
MAX_IMAGE_BYTES = 3_000_000  # Claude takes 5 MB after encoding; ad pictures are far smaller

SYSTEM = (
    "You tag marketing material for an online store selling hand block-printed cotton home "
    "textiles (bedding, quilts, table and kitchen linen, cushion covers) made by artisans in "
    "Jaipur, India. You classify; you do not write copy. Pick the single closest allowed value "
    "for every field. Use 'other' only when no value fits, 'mixed' or 'multicolor' when several "
    "prints or colors dominate equally. Keep 'note' to one short sentence explaining an uncertain "
    "choice, or leave it empty."
)


def _enum(values: tuple[str, ...]) -> dict[str, Any]:
    return {"type": "string", "enum": list(values)}


PRODUCT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["print", "color", "category", "season_fit", "note"],
    "properties": {
        "print": _enum(taxonomy.PRINTS),
        "color": _enum(taxonomy.COLORS),
        "category": _enum(taxonomy.CATEGORIES),
        "season_fit": _enum(taxonomy.SEASON_FITS),
        "note": {"type": "string"},
    },
}

AD_FIELDS: dict[str, tuple[str, ...]] = {
    "hook_type": taxonomy.HOOK_TYPES,
    "visual_style": taxonomy.VISUAL_STYLES,
    "print": taxonomy.PRINTS,
    "color": taxonomy.COLORS,
    "category": taxonomy.CATEGORIES,
}
DETAILS_PROMPT = (
    "offer is the deal the words or picture promise; answer 'no_offer' when there is none. "
    "audience is who the ad speaks to; answer 'everyone' when it names nobody.\n"
)
NO_PRODUCT = "none"
MAX_CANDIDATES = 60


def ad_fields() -> dict[str, tuple[str, ...]]:
    """The tags an ad has: with offer and audience while CREATIVE_TAG_DETAILS is on."""
    return taxonomy.OWN_AD_FIELDS if tag_details_on() else AD_FIELDS


def ad_schema(candidates: list[str]) -> dict[str, Any]:
    """The schema for one ad: the fixed tags, plus `product_handle` limited to that ad's candidate
    products (or "none"), so Claude can only name a product that exists."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": [*ad_fields(), "product_handle", "hook_text", "note"],
        "properties": {
            **{k: _enum(v) for k, v in ad_fields().items()},
            "product_handle": _enum((*candidates, NO_PRODUCT)),
            "hook_text": {"type": "string"},
            "note": {"type": "string"},
        },
    }


AD_SCHEMA = ad_schema([])  # the shape without candidates (tests and documentation)


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z]+", text.lower()) if len(w) > 3}


def candidate_products(
    ad: dict[str, Any],
    product_map: dict[str, dict[str, Any]],
    collection_map: dict[str, dict[str, Any]],
) -> list[str]:
    """The products an ad may show: those of the collection it links to, else the products whose
    titles share the most words with the ad's name and copy. At most MAX_CANDIDATES."""
    from . import patterns

    handle = patterns.product_handle(ad.get("link_url"))
    if handle and handle in product_map:
        return [handle]
    collection = collection_map.get(patterns.collection_handle(ad.get("link_url")) or "")
    if collection:
        in_collection = [h for h in collection.get("product_handles") or [] if h in product_map]
        if in_collection:
            return in_collection[:MAX_CANDIDATES]
    words = _words(f"{ad.get('name') or ''} {ad.get('headline') or ''}")
    if not words:
        return []
    scored = [(len(words & _words(str(p.get("title") or ""))), h) for h, p in product_map.items()]
    return [h for score, h in sorted(scored, key=lambda s: (-s[0], s[1])) if score > 0][
        :MAX_CANDIDATES
    ]


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _image_block(url: str) -> dict[str, Any] | None:
    """The picture as Claude takes it, or None when it cannot be used.

    Meta's signed picture links expire and may not be open to Claude's servers, so those pictures
    are downloaded here and sent themselves. Other pictures (Shopify) are sent as a link. Only
    Meta's own picture host is ever fetched.
    """
    parts = urlsplit(url)
    if parts.scheme != "https":
        return None
    if not (parts.hostname or "").endswith(".fbcdn.net"):
        return dict(claude._image_block(url))
    try:
        r = httpx.get(url, timeout=IMAGE_TIMEOUT)
    except httpx.HTTPError as exc:
        log.info("Creative tagging: ad picture not downloaded (%s)", type(exc).__name__)
        return None
    kind = r.headers.get("content-type", "").split(";")[0].strip().lower()
    if r.status_code != 200 or kind not in IMAGE_TYPES or len(r.content) > MAX_IMAGE_BYTES:
        log.info("Creative tagging: ad picture not usable (HTTP %d, %s)", r.status_code, kind)
        return None
    data = base64.b64encode(r.content).decode("ascii")
    return {"type": "image", "source": {"type": "base64", "media_type": kind, "data": data}}


def _ask(
    prompt: str, image_url: str | None, schema: dict[str, Any], brand: str, kind: str = KIND
) -> tuple[dict[str, Any], str]:
    """One schema-constrained Claude call, with the picture when there is one.

    When Claude cannot use the picture the call is repeated once with text only rather than
    failing the item. `kind` is what the call is recorded as (the weekly agent has its own).
    """
    agent_budget.check(kind, brand)  # 429 daily_limit: nothing is sent to Claude
    blocks: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    image = _image_block(image_url) if image_url else None
    if image:
        try:
            data, model = claude._structured(
                SYSTEM,
                [image, *blocks],
                schema,
                "low",
                max_tokens=4000,
                model=TAG_MODEL,
            )
            ai_budget.record(claude.take_usage(), brand, kind)
            return data, model
        except claude.ClaudeError as exc:
            ai_budget.record(claude.take_usage(), brand, kind)
            if exc.kind in ("refusal", "truncated", "invalid_output"):
                raise
            log.info("Creative tagging: image not usable (%s); retrying with text only", exc.kind)
    data, model = claude._structured(
        SYSTEM, blocks, schema, "low", max_tokens=4000, model=TAG_MODEL
    )
    ai_budget.record(claude.take_usage(), brand, kind)
    return data, model


def _checked(raw: dict[str, Any], allowed: dict[str, tuple[str, ...]]) -> dict[str, str]:
    out: dict[str, str] = {}
    for field in allowed:
        value = str(raw.get(field) or "")
        if value not in allowed[field]:
            raise claude.ClaudeError(
                f"Claude returned {value!r} for {field}, which is not an allowed value.",
                "invalid_output",
            )
        out[field] = value
    return out


# ---------------------------------------------------------------------------------- ads
def _ads_client() -> Any:
    from ..ads.config import ads_client
    from ..shipping.supabase import SupabaseClient

    c = ads_client()
    assert isinstance(c, SupabaseClient)  # noqa: S101 - narrows the lazily built client
    return c


def store_ads(
    brand: str, since: date | None = None, ad_ids: list[str] | None = None
) -> dict[str, dict[str, Any]]:
    """The store's ads from ads.ads (with their copy when synced), by id; with `since`, only those
    made on that day or later, with `ad_ids` only those."""
    from . import service

    store_for(brand)
    ads = _ads_client()
    if is_new_db(ads):
        return _new_db_ads(brand, ads, since, ad_ids)
    accounts = ads.select("accounts", [("select", "key"), ("brand", f"eq.{brand}")], limit=50).rows
    keys = ",".join(str(a["key"]) for a in accounts if a.get("key"))
    return service.ad_details(ads, keys, since, ad_ids) if keys else {}


def _new_db_ads(
    brand: str, ads: Any, since: date | None = None, ad_ids: list[str] | None = None
) -> dict[str, dict[str, Any]]:
    """`store_ads` on the new database: flowmerce.ads_ad with its creative, by the platform's ad
    id (external_id, the id creative_ad_tag uses); `key` is the new database's own id, which the
    daily figures use."""
    from ..ads.data import store_of
    from . import service

    rows = service.new_db_ads(ads, str(store_of(brand, ads)["id"]), since, ad_ids)
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        ad_id = str(r.get("external_id") or "")
        if not ad_id:
            continue
        creative = r.get("ads_creative") or {}
        out[ad_id] = {
            "id": ad_id,
            "key": str(r.get("id") or ""),
            "account_key": "",
            "format": creative.get("format") or "",
            "name": r.get("name") or "",
            "thumbnail_url": creative.get("thumbnail_url"),
            "created_time": r.get("src_created_at"),
            "primary_text": creative.get("primary_text"),
            "headline": creative.get("headline"),
            "link_url": creative.get("link_url"),
        }
    return out


def tags_by_ad(brand: str, ad_ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """creative.ad_tag rows of the store (or only those of `ad_ids`), by ad id."""
    from .service import select_all

    rows = select_all(
        products.client(),
        "ad_tag",
        [
            ("select", "*"),
            ("store", f"eq.{store_for(brand)}"),
            *([("ad_id", f"in.({','.join(ad_ids)})")] if ad_ids else []),
        ],
        "ad_id.asc",
    )
    return {str(r["ad_id"]): r for r in rows}


def _is_old(tag: dict[str, Any] | None) -> bool:
    """Whether this is Claude's own, unconfirmed tag from before it was shown the ads."""
    if tag is None or tag.get("source") != "ai" or tag.get("confirmed"):
        return False
    try:
        made = datetime.fromisoformat(str(tag.get("updated_at")))
    except ValueError:
        return True
    return (made if made.tzinfo else made.replace(tzinfo=UTC)) < SEES_ADS_SINCE


def _lacks_details(tag: dict[str, Any] | None) -> bool:
    """Whether this is Claude's own, unconfirmed tag from before ads had an offer and audience."""
    if not tag_details_on() or tag is None or creative_groups.by_person(tag):
        return False
    return not (tag.get("offer") and tag.get("audience"))


def _one_per_creative(
    ad_ids: Iterable[str], ads: dict[str, dict[str, Any]], tags: dict[str, dict[str, Any]]
) -> list[str]:
    """The first ad of each creative, in the order given, leaving out creatives a person has
    settled; every ad while CREATIVE_TAG_DETAILS is off."""
    if not tag_details_on():
        return list(ad_ids)
    creative = creative_groups.creative_by_store_ad(ads)
    seen = {creative[i] for i, t in tags.items() if i in creative and creative_groups.by_person(t)}
    out = []
    for ad_id in ad_ids:
        if ad_id in creative and creative[ad_id] not in seen:
            seen.add(creative[ad_id])
            out.append(ad_id)
    return out


def retag_ads(brand: str, ad_ids: Any, limit: int) -> dict[str, Any]:
    """Make up to `limit` of Claude's old ad tags again, in the order of `ad_ids` (the page sends
    the highest spend first). Tags a person set or confirmed are never touched, and an ad with
    neither picture nor text is left as it is: Claude would know no more than before. `oldLeft`
    says how many of `ad_ids` still have an old tag."""
    if not isinstance(ad_ids, list) or not all(isinstance(i, str) for i in ad_ids):
        raise ValueError("adIds must be a list of ad ids.")
    ads = store_ads(brand)
    tags = tags_by_ad(brand)
    old = [
        i
        for i in _one_per_creative(dict.fromkeys(ad_ids), ads, tags)
        if (_is_old(tags.get(i)) or _lacks_details(tags.get(i)))
        and any(ads.get(i, {}).get(k) for k in ("thumbnail_url", "headline", "primary_text"))
    ]
    out = tag_ads(brand, limit, only=old[:limit])
    return {**out, "oldLeft": len(old) - out["tagged"]}


def tag_ads(
    brand: str,
    limit: int,
    retag: bool = False,
    skip: set[str] | None = None,
    only: list[str] | None = None,
    kind: str = KIND,
) -> dict[str, Any]:
    """Ask Claude to tag up to `limit` untagged ads, newest first, WORKERS at a time. Ads in
    `skip` (ones that already failed in this run) are left out. With `only` (see `retag_ads`),
    exactly those ads are tagged again, unless a person has set or confirmed their tags."""
    if not 1 <= limit <= MAX_BATCH:
        raise ValueError(f"limit must be between 1 and {MAX_BATCH}.")
    store = store_for(brand)
    products.require_live("Tagging with Claude")
    ads = store_ads(brand)
    tags = tags_by_ad(brand)
    product_map = products.by_handle(brand)
    collection_map = products.collections(brand)
    creatives = creative_groups.creative_by_store_ad(ads) if tag_details_on() else {}
    filled = _fill_from_copies(store, creatives, tags) if creatives and only is None else {}
    tags = {**tags, **filled}

    skip = skip or set()

    def wanted(ad_id: str) -> bool:
        if ad_id in skip or (only is not None and ad_id not in only):
            return False
        tag = tags.get(ad_id)
        if tag is None:
            return True
        again = retag or only is not None
        return again and tag.get("source") == "ai" and not tag.get("confirmed")

    newest = sorted(
        (a for i, a in ads.items() if wanted(i)),
        key=lambda a: str(a.get("created_time") or ""),
        reverse=True,
    )
    chosen_ids = set(_one_per_creative([str(a["id"]) for a in newest], ads, tags)[:limit])
    todo = [a for a in newest if str(a["id"]) in chosen_ids]

    def one(ad: dict[str, Any]) -> dict[str, Any]:
        """Tag one ad and its copies; the failure to report, or {"done": ids} when saved."""
        candidates = candidate_products(ad, product_map, collection_map)
        listed = "\n".join(
            f"- {h}: {product_map[h].get('title') or ''}" for h in candidates if h in product_map
        )
        prompt = (
            "Classify this Meta ad.\n"
            f"Format: {ad.get('format') or ''}\n"
            f"Headline: {ad.get('headline') or ''}\n"
            f"Primary text: {ad.get('primary_text') or ''}\n"
            f"Ad name (internal): {ad.get('name') or ''}\n"
            f"Links to: {ad.get('link_url') or '(no link)'}\n"
            "hook_type is the angle of the opening line or first visual. hook_text is that "
            "opening line copied as written, or a few words describing the opening visual when "
            "there is no text. category is the kind of product the ad sells. product_handle is "
            "the one product below that the ad clearly shows; answer 'none' when it shows a "
            "range, several products, or you are not sure. The image, if attached, is the ad's "
            "thumbnail.\n"
            f"{DETAILS_PROMPT if tag_details_on() else ''}"
            f"Candidate products:\n{listed or '(none)'}"
        )
        try:
            raw, model = _ask(prompt, ad.get("thumbnail_url"), ad_schema(candidates), brand, kind)
            values = _checked(raw, ad_fields())
        except claude.ClaudeError as exc:
            return {"id": str(ad["id"]), "name": ad.get("name") or "", "error": str(exc)}
        chosen = str(raw.get("product_handle") or "")
        row = {
            "store": store,
            **values,
            "product_handle": chosen if chosen in candidates else None,
            "hook_text": str(raw.get("hook_text") or "")[:300],
            "source": "ai",
            "confirmed": False,
            "note": str(raw.get("note") or "")[:300],
            "model": model,
        }
        if not creatives:
            _save_ad_tags([str(ad["id"])], row)
            return {"done": [str(ad["id"])]}
        copies = creative_groups.copies_of(str(ad["id"]), creatives)
        _save_claudes_tags(copies, tags, row)
        return {"done": copies}

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, todo))
    failed = [r for r in results if "done" not in r]
    done_ids = [i for r in results if "done" in r for i in r["done"]]
    left = sum(1 for i in ads if i not in tags and i not in done_ids)
    return {
        "brand": brand,
        "tagged": len(results) - len(failed),
        "taggedIds": [*done_ids, *filled],
        "failed": failed,
        "untaggedLeft": left,
    }


def _fill_from_copies(
    store: str, creatives: dict[str, str], tags: dict[str, dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """Save the tags its copies have for every ad without any, so Claude is not asked (and paid)
    again for a creative that is tagged; the saved rows, by ad id."""
    shared = creative_groups.share_tags(creatives, tags)
    kept = (*ad_fields(), "product_handle", "source", "confirmed")
    new = {
        i: {**{k: row.get(k) for k in kept}, "hook_text": row.get("hook_text") or ""}
        for i, row in shared.items()
        if i not in tags
    }
    if new:
        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            list(pool.map(_add_ad_tag, [{"ad_id": i, "store": store, **r} for i, r in new.items()]))
    return new


def _save_claudes_tags(
    ad_ids: list[str], known: dict[str, dict[str, Any]], values: dict[str, Any]
) -> None:
    """Save Claude's answer for the copies of a creative, never over a person's tags. The check and
    the write are one step: somebody may have saved while Claude was answering."""
    had_tags = [i for i in ad_ids if i in known]
    if had_tags:
        with _columns_explained():
            products.client().update(
                "ad_tag",
                [("ad_id", f"in.({','.join(had_tags)})"), ("source", "eq.ai"),
                 ("confirmed", "eq.false")],
                values,
            )
    for i in ad_ids:
        if i not in known:
            _add_ad_tag({"ad_id": i, **values})


def _add_ad_tag(row: dict[str, Any]) -> None:
    """Save the tags of an ad that had none; when somebody saved them meanwhile, theirs stay."""
    from ..shipping.supabase import SupabaseError

    try:
        with _columns_explained():
            products.client().insert("ad_tag", row)
    except SupabaseError as exc:
        if exc.state != "conflict":
            raise
        log.info("Ad %s was tagged meanwhile; those tags stay.", row["ad_id"])


def _save_ad_tags(ad_ids: list[str], values: dict[str, Any]) -> None:
    """Save the same tags for these ads."""
    _upsert_ad_tags([{"ad_id": i, **values} for i in ad_ids])


def _upsert_ad_tags(rows: list[dict[str, Any]]) -> None:
    """Upsert ad_tag rows; explain when a column is not there yet."""
    with _columns_explained():
        products.client().upsert("ad_tag", rows, on_conflict="ad_id")


@contextmanager
def _columns_explained() -> Iterator[None]:
    """Say which SQL file to run when a column of ad_tag is not there yet."""
    from ..shipping.supabase import SupabaseError

    try:
        yield
    except SupabaseError as exc:
        if exc.code == "PGRST204" and tag_details_on():
            raise products.NotConfiguredError(
                "The offer and audience columns are missing: run "
                "new-database-sql/creative_tag_details.sql in Supabase."
            ) from None
        if exc.code == "PGRST204":
            raise products.NotConfiguredError(
                "The ad category and product columns are missing: run "
                "db/central/121_creative_collections.sql in Supabase."
            ) from None
        raise


def update_ad(brand: str, ad_id: str, fields: dict[str, Any]) -> dict[str, Any]:
    """Set an ad's tags by hand, or confirm Claude's (`{"confirmed": true}`)."""
    store = store_for(brand)
    products.require_live("Editing tags")
    if ad_id not in store_ads(brand):
        raise products.NotFoundError(f"No ad {ad_id!r} for {brand}.")
    changes: dict[str, Any] = {}
    for key, value in fields.items():
        if key == "confirmed":
            continue
        if key in ("hook_text", "note"):
            changes[key] = str(value or "")[:300]
        elif key == "product_handle":
            handle = str(value or "").strip().lower()
            if handle and handle not in products.by_handle(brand):
                raise taxonomy.InvalidTagError(f"No product {handle!r} for {brand}.")
            changes[key] = handle or None
        else:
            changes[key] = taxonomy.check_value(key, str(value or ""), ad_fields())
    if not changes and not fields.get("confirmed"):
        raise taxonomy.InvalidTagError("Nothing to change: send tag values or confirmed=true.")
    c = products.client()
    existing = tags_by_ad(brand).get(ad_id)
    row: dict[str, Any] = {"ad_id": ad_id, "store": store, "confirmed": True}
    if changes or existing is None:
        row["source"] = "manual"
    row.update(changes)
    if existing is None:
        _upsert_ad_tags([row])
    else:
        c.update(
            "ad_tag", [("ad_id", f"eq.{ad_id}")], {k: v for k, v in row.items() if k != "ad_id"}
        )
    return dict(c.select("ad_tag", [("select", "*"), ("ad_id", f"eq.{ad_id}")], limit=1).rows[0])


def confirm_creatives(brand: str, ad_ids: Any) -> dict[str, Any]:
    """Confirm Claude's tags on these ads and all their copies as they are (CREATIVE_TAG_DETAILS).
    An ad may only borrow its tags from a copy, so the copies are confirmed with it."""
    if not isinstance(ad_ids, list) or not all(isinstance(i, str) for i in ad_ids):
        raise ValueError("adIds must be a list of ad ids.")
    creatives = creative_groups.creative_by_store_ad(store_ads(brand))
    chosen = {creatives[i] for i in ad_ids if i in creatives}
    ids = [
        i
        for i, tag in tags_by_ad(brand).items()
        if creatives.get(i) in chosen and not creative_groups.by_person(tag)
    ]
    for start in range(0, len(ids), review.MAX_IDS):
        review.confirm_ads(brand, ids[start : start + review.MAX_IDS])
    return {"brand": brand, "confirmed": len(ids)}


def settle_creative(brand: str, ad_id: str, fields: dict[str, Any]) -> list[str]:
    """Save a person's tags for an ad and all its copies (CREATIVE_TAG_DETAILS); the ids saved.
    Every tag must be there, so copies cannot end up half settled; an empty product means the ad
    shows a range. One write: either every copy is saved or none is."""
    store = store_for(brand)
    products.require_live("Editing tags")
    creatives = creative_groups.creative_by_store_ad(store_ads(brand))
    if ad_id not in creatives:
        raise products.NotFoundError(f"No ad {ad_id!r} for {brand}.")
    missing = [f.replace("_", " ") for f in creative_groups.FIELDS if not fields.get(f)]
    if missing:
        raise taxonomy.InvalidTagError(f"Choose these too, then save: {', '.join(missing)}.")
    values: dict[str, Any] = {
        f: taxonomy.check_value(f, str(fields[f]), taxonomy.OWN_AD_FIELDS)
        for f in creative_groups.FIELDS
    }
    handle = str(fields.get("product_handle") or "").strip().lower()
    if handle and handle not in products.by_handle(brand):
        raise taxonomy.InvalidTagError(f"No product {handle!r} for {brand}.")
    if "hook_text" in fields:
        values["hook_text"] = str(fields["hook_text"] or "")[:300]
    ids = creative_groups.copies_of(ad_id, creatives)
    _save_ad_tags(
        ids,
        {
            "store": store,
            **values,
            "product_handle": handle or None,
            "source": "manual",
            "confirmed": True,
        },
    )
    return ids


# ------------------------------------------------------------------------------ products
def tag_products(
    brand: str,
    limit: int,
    retag: bool = False,
    skip: set[str] | None = None,
    kind: str = KIND,
) -> dict[str, Any]:
    """Ask Claude for print, color, category and season fit of up to `limit` untagged products,
    WORKERS at a time. Products in `skip` (failed earlier in this run) are left out."""
    if not 1 <= limit <= MAX_BATCH:
        raise ValueError(f"limit must be between 1 and {MAX_BATCH}.")
    store = store_for(brand)
    products.require_live("Tagging with Claude")
    rows = products.listing(brand)

    skip = skip or set()

    def wanted(p: dict[str, Any]) -> bool:
        if p.get("handle") in skip:
            return False
        if not p.get("source"):
            return True
        return retag and p.get("source") == "ai" and not p.get("confirmed")

    todo = [p for p in rows if wanted(p)][:limit]

    def one(p: dict[str, Any]) -> dict[str, str]:
        """Tag one product; the failure to report, or {"done": handle} when it was saved."""
        prompt = (
            "Classify this product.\n"
            f"Title: {p.get('title') or ''}\n"
            f"Product type: {p.get('product_type') or ''}\n"
            "The image, if attached, is the product's main photo."
        )
        try:
            raw, model = _ask(prompt, p.get("image_url"), PRODUCT_SCHEMA, brand, kind)
            values = _checked(raw, taxonomy.PRODUCT_FIELDS)
        except claude.ClaudeError as exc:
            return {"id": p["handle"], "name": p.get("title") or "", "error": str(exc)}
        # When the product type or title says the same as Claude, nobody needs to review it.
        agreed = review.check({**p, **values})["ok"]
        products.client().update(
            "product",
            [("store", f"eq.{store}"), ("handle", f"eq.{p['handle']}"), ("confirmed", "eq.false")],
            {
                **values,
                "confirmed": agreed,
                "source": "ai",
                "note": str(raw.get("note") or "")[:300],
                "model": model,
                "tagged_at": _now(),
            },
        )
        return {"done": str(p["handle"])}

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(one, todo))
    failed = [r for r in results if "done" not in r]
    done_ids = [r["done"] for r in results if "done" in r]
    tagged = len(done_ids)
    left = sum(1 for p in rows if not p.get("source")) - sum(1 for p in todo if not p.get("source"))
    return {
        "brand": brand,
        "tagged": tagged,
        "taggedIds": done_ids,
        "failed": failed,
        "untaggedLeft": max(0, left + len(failed)),
    }


# ------------------------------------------------------------------------- tag all (background)
JOB_KINDS = ("products", "ads")
BATCH = 20
MAX_BATCHES = 500

_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()


def _job_key(brand: str, kind: str) -> str:
    return f"{brand}:{kind}"


def jobs(brand: str) -> dict[str, Any]:
    """The tag-all job of each kind for a brand: idle, running, done or stopped, with counts."""
    store_for(brand)
    with _jobs_lock:
        return {
            kind: dict(_jobs.get(_job_key(brand, kind)) or {"status": "idle"}) for kind in JOB_KINDS
        }


def _run_all(brand: str, kind: str, by: str) -> None:
    """Tag every untagged item of one kind, BATCH at a time, until none is left, nothing more can
    be tagged, or today's Claude limit is reached. Never raises: the page reads the job state."""
    from ..seo.util import HttpError

    key = _job_key(brand, kind)
    tag = tag_products if kind == "products" else tag_ads
    failed: dict[str, dict[str, str]] = {}
    done: set[str] = set()  # tagged in this run: never sent again, even if a save did not stick

    def update(**values: Any) -> None:
        with _jobs_lock:
            _jobs[key].update(values)

    try:
        for _ in range(MAX_BATCHES):
            result = tag(brand, BATCH, skip=set(failed) | done)
            done.update(result["taggedIds"])
            for f in result["failed"]:
                failed[f["id"]] = f
            with _jobs_lock:
                job = _jobs[key]
                job["tagged"] += result["tagged"]
                job["failed"] = len(failed)
                job["left"] = result["untaggedLeft"]
                if result["failed"]:  # keep the last error seen, not only this batch's
                    job["lastError"] = result["failed"][-1]["error"]
            if result["tagged"] == 0 and not result["failed"]:
                break  # nothing left that has not failed
        update(
            status="done",
            finished_at=_now(),
            message="All done." if not failed else f"{len(failed)} could not be tagged.",
        )
    except HttpError as exc:
        status = "stopped" if exc.code == "daily_limit" else "failed"
        update(status=status, finished_at=_now(), message=exc.message)
    except Exception as exc:  # noqa: BLE001 - background thread boundary; shown on the page
        log.exception("Creative tag-all %s for %s failed", kind, brand)
        update(status="failed", finished_at=_now(), message=str(exc)[:300])


def start_all(brand: str, kind: str, by: str) -> dict[str, Any]:
    """Start tagging every untagged product or ad of a brand in the background."""
    from ..seo.util import HttpError

    if kind not in JOB_KINDS:
        raise ValueError(f"kind must be one of {', '.join(JOB_KINDS)}.")
    store_for(brand)
    products.require_live("Tagging with Claude")
    if not claude.configured():
        raise HttpError(412, "ANTHROPIC_API_KEY is not set on the server.", "pending_setup")
    key = _job_key(brand, kind)
    with _jobs_lock:
        if (_jobs.get(key) or {}).get("status") == "running":
            return jobs(brand)
        ai_budget.check(KIND)  # 429 daily_limit before anything starts
        _jobs[key] = {
            "status": "running",
            "tagged": 0,
            "failed": 0,
            "left": None,
            "lastError": None,
            "message": None,
            "by": by,
            "started_at": _now(),
        }
    threading.Thread(
        target=_run_all, args=(brand, kind, by), name=f"creative-tag-all-{key}", daemon=True
    ).start()
    return jobs(brand)

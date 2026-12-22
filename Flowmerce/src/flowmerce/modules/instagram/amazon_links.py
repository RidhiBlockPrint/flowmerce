"""The Amazon links of a post (owner, 22 Dec 2026, decision E6;
docs/plans/instagram-content-engine.md, section 6): each product's own listing, built from the
product number (ASIN) Amazon reports beside our sizes, and the store's Amazon page for everything
else.

A product's link is used only while Amazon holds some of it to sell; the size Amazon holds most of
opens. A tagged (Amazon Attribution) link the team pasted for a product takes its place, because
only that one lets Amazon count what a post sold. A stock figure older than STOCK_DAYS counts for
nothing: Amazon stopped naming that size, or the stock job stopped. Flowmerce never opens an Amazon
page: that a link shows the right listing is checked by a person, once.

Errors: a link that is not Amazon's is refused with what to paste; a stock list that cannot be read
is quiet and logged, and the store's page is used with the reason beside it.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Collection, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import urlsplit

from ..shipping.supabase import SupabaseError
from . import data
from .side_by_side import together

log = logging.getLogger(__name__)

Row = dict[str, Any]
LINK: Final = "ig_amazon_link"
LISTING: Final = "ig_amazon_listing"
STORE_PAGE: Final = ""  # the "handle" the store's own page is kept under
ASIN: Final = re.compile(r"[A-Z0-9]{10}")
SHORT_HOSTS: Final = ("amzn.to", "a.co")  # Amazon's own short links
ROWS_AT_MOST: Final = 1000
STOCK_DAYS: Final = 3  # the stock job reads Amazon every six hours


# ------------------------------------------------------------------------------------- the rules
def links(
    products: Collection[Mapping[str, Any]],
    listings: Collection[Mapping[str, Any]],
    pasted: Mapping[str, str],
    store_name: str,
) -> Row:
    """What the post links to: {main: {url, title} or None, why, products: [{id, title, url, pasted,
    why}], store_page}. `pasted` is a product's tagged link, in use or waiting for stock. `why` says
    what is missing when the main link is not a product's own."""
    page = pasted.get(STORE_PAGE)
    lines = [_product_link(p, listings, pasted) for p in products]
    first = next((x for x in lines if x["url"]), None)
    if first:
        main = {"url": first["url"], "title": first["title"]}
        return {"main": main, "why": "", "products": lines, "store_page": page}
    why = " ".join(x["why"] for x in lines) or "No product is chosen for this post."
    if page is None:
        why += f" Add the Amazon store page of {store_name}: it is used for posts like this one."
        return {"main": None, "why": why, "products": lines, "store_page": None}
    main = {"url": page, "title": f"{store_name} on Amazon"}
    return {"main": main, "why": why, "products": lines, "store_page": page}


def _product_link(
    product: Mapping[str, Any], listings: Collection[Mapping[str, Any]], pasted: Mapping[str, str]
) -> Row:
    handle, title = str(product["id"]), str(product["title"])
    held: Counter[str] = Counter()
    for r in listings:
        if r["handle"] == handle and ASIN.fullmatch(str(r["asin"])):
            held[r["asin"]] += max(0, int(r["fulfillable"] or 0))
    tagged = pasted.get(handle)
    line = {"id": handle, "title": title, "url": None, "pasted": tagged, "why": ""}
    waits = " Its tagged link is kept until Amazon can sell it." if tagged else ""
    if not held:
        why = f"Amazon named no product number for {title} in the last {STOCK_DAYS} days."
        return {**line, "why": why + waits}
    asin = min(held, key=lambda a: (-held[a], a))
    if not held[asin]:
        return {**line, "why": f"Amazon has none of {title} to sell." + waits}
    return {**line, "url": tagged or f"https://www.amazon.com/dp/{asin}"}


def is_amazon(url: str) -> bool:
    """Whether the address leads to Amazon's US shop or one of its own short links. A backslash is
    refused: a browser reads it as a slash and opens what stands before it."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    ours = host == "amazon.com" or host.endswith(".amazon.com") or host in SHORT_HOSTS
    return parts.scheme == "https" and ours and not re.search(r"[\s\\]", url)


# ------------------------------------------------------------------------------------ the database
def of_post(post: Row, store_name: str, now: datetime) -> Row:
    """The post's links as things stand now."""
    products = post.get("products") or []
    store_id = post["store_id"]
    handles = [str(p["id"]) for p in products]
    pasted, (listings, unread) = together(
        lambda: _pasted(store_id, handles), lambda: _listings(store_id, handles, now)
    )
    found = links(products, listings, pasted, store_name)
    if unread:
        found["why"] = "Amazon's stock list could not be read, so no product link is offered."
        found["products"] = [{**p, "why": ""} for p in found["products"]]
    return found


def save(store_id: str, handle: str, url: str, by: str) -> None:
    """Keep a pasted address (the last one pasted counts); an empty one takes it away."""
    if not url:
        mine = [("store_id", f"eq.{store_id}"), ("handle", f"eq.{handle}")]
        data._client().delete_returning(LINK, mine)
        return
    row = {"store_id": store_id, "handle": handle, "url": url, "updated_by": by,
           "updated_at": data.now_iso()}  # fmt: skip
    data._client().upsert(LINK, [row], "store_id,handle")


def _pasted(store_id: str, handles: list[str]) -> dict[str, str]:
    params = [
        ("select", "handle,url"),
        ("store_id", f"eq.{store_id}"),
        ("handle", _any_of([STORE_PAGE, *handles])),
    ]
    rows = data._client().select(LINK, params, limit=ROWS_AT_MOST).rows
    return {str(r["handle"]): str(r["url"]) for r in rows}


def _listings(store_id: str, handles: list[str], now: datetime) -> tuple[list[Row], bool]:
    """Amazon's numbers of these products from the last STOCK_DAYS, and whether they could not be
    read."""
    if not handles:
        return [], False
    params = [
        ("select", "handle,asin,fulfillable"),
        ("store_id", f"eq.{store_id}"),
        ("handle", _any_of(handles)),
        ("as_of", f"gte.{(now - timedelta(days=STOCK_DAYS)).astimezone(UTC).isoformat()}"),
    ]
    try:
        return data._client().select(LISTING, params, limit=ROWS_AT_MOST).rows, False
    except SupabaseError as e:
        log.warning("Instagram: Amazon's product numbers were not read (%s)", e.message)
        return [], True


def _any_of(handles: list[str]) -> str:
    return "in.(" + ",".join('"' + h.replace('"', "") + '"' for h in handles) + ")"

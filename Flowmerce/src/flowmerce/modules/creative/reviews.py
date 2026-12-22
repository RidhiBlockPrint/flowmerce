"""Creative Strategist > Customer words: the stores' reviews, read from Judge.me and kept without
any person in them (Creative redesign step 4, part C, owner 22 Dec 2026; behind CREATIVE_REVIEWS;
docs/plans/creative-material.md). review_themes.py sorts them.

Kept in flowmerce.creative_review: stars, text, product and date. The customer's name, email and
phone are never stored, and are taken out of the text where the customer wrote them. Only reviews
Judge.me marks as from a verified buyer count as the store's own; every other one is treated as
imported (from another provider, or not known), used for themes and never quoted (owner's decision
5).

Errors: loudly to the person: Judge.me's own reason, reviews that cannot be kept (before
new-database-sql/creative_reviews.sql has run the message names it), or reviews that come without
the fields this needs. Reading is safe to repeat: one row per review. A complete read also removes
the reviews the store has since hidden or deleted; a read that failed or was cut short removes none.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from typing import Any, Final

from ..seo.integrations import judgeme
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import products
from .config import store_for
from .versions import NotReadyError

log = logging.getLogger(__name__)

REVIEW: Final = "review"
PAGES_AT_ONCE: Final = 3  # one request reads these; the page then asks for the next ones
MOST_PAGES: Final = 500  # a list that never ends is not read for ever
TEXT_MAX: Final = 2000
MISSING = "Reviews cannot be kept until new-database-sql/creative_reviews.sql is run in Supabase."
GONE = "(removed)"
EMAIL = re.compile(r"\S+@\S+\.\w+")
LINK = re.compile(r"(?:https?://|www\.)\S+", re.I)
PHONE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
VERIFIED: Final = frozenset({"buyer", "verified_buyer", "verified-buyer", "true"})
NOT_SHOWN: Final = frozenset({"spam", "false"})

Row = dict[str, Any]
_reads: dict[str, tuple[int, str]] = {}  # by brand: the page a full read goes on with, its start


# --------------------------------------------------------------------------- one review
def clean(raw: Mapping[str, Any]) -> Row | None:
    """What is kept of a review; None for one without text or stars, or that the store hides."""
    text = str(raw.get("body") or "").strip()
    rating, review_id = _whole(raw.get("rating")), _whole(raw.get("id"))
    if not text or review_id is None or rating is None or not 1 <= rating <= 5:
        return None
    if raw.get("hidden") is True or str(raw.get("curated") or "").lower() in NOT_SHOWN:
        return None
    person = raw.get("reviewer")
    name = str(person.get("name") or "") if isinstance(person, Mapping) else ""
    handle = str(raw.get("product_handle") or "").strip().lower()
    return {
        "review_id": str(review_id),
        "rating": rating,
        "title": nameless(str(raw.get("title") or ""), name)[:200],
        "body": nameless(text, name)[:TEXT_MAX],
        "product_handle": handle or None,
        "imported": str(raw.get("verified") or "").lower() not in VERIFIED,
        "written_at": _moment(raw.get("created_at")),
    }


def _whole(value: Any) -> int | None:
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _moment(value: Any) -> str | None:
    try:
        at = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (at if at.tzinfo else at.replace(tzinfo=UTC)).isoformat()


def nameless(text: str, name: str) -> str:
    """The text without the reviewer's name, emails, phone numbers and links."""
    for pattern in (EMAIL, LINK, PHONE):
        text = pattern.sub(GONE, text)
    for part in sorted(set(re.findall(r"[^\W\d_]{2,}", name)), key=len, reverse=True):
        # Two letters are often a word ("an"), so those go only with a capital, as a name has.
        short = len(part) == 2
        forms = f"{part.title()}|{part.upper()}" if short else part
        text = re.sub(rf"\b(?:{forms})\b", GONE, text, flags=0 if short else re.I)
    return re.sub(r"\s+", " ", text).strip()


# ------------------------------------------------------------------------------- reading
def read(brand: str, page: int) -> Row:
    """Read the next pages of Judge.me and keep them. `next` is the page to go on with, None at the
    end: the order of Judge.me's list is not promised, so every read goes through all of it."""
    from ..seo.config import config as seo_config

    products.require_live("Reading reviews")
    if page < 1:
        raise products.NotFoundError("Reviews start at page 1: press Read reviews again.")
    saving(lambda: products.client().select(REVIEW, [("select", "review_id")], limit=1))
    shop = seo_config.brands[brand].shop_domain
    began = _began(brand, page)
    kept = 0
    for n in range(page, page + PAGES_AT_ONCE):
        if n > MOST_PAGES:
            raise HttpError(502, f"Judge.me's list has over {MOST_PAGES} pages.", "judgeme_failed")
        try:
            found = judgeme.reviews(brand, shop, n)
        except judgeme.JudgeMeError as e:
            raise HttpError(502, str(e), "judgeme_failed") from None
        if not found:
            if began and n > 1:  # an empty list says nothing about the reviews kept before
                _remove_gone(brand, began)
            return {"next": None, "kept": kept}
        if not any("body" in r and "rating" in r for r in found):
            raise HttpError(
                502, "Judge.me's reviews came without their text or stars.", "judgeme_failed"
            )
        kept += _keep(brand, found)
    if began:
        _reads[brand] = (page + PAGES_AT_ONCE, began)
    return {"next": page + PAGES_AT_ONCE, "kept": kept}


def _began(brand: str, page: int) -> str | None:
    """When the full read that this page belongs to began; None when it does not go on from the
    last pages read (another person's read, a failure or a restart in between)."""
    goes_on, began = _reads.pop(brand, (None, None))
    if page == 1:
        return datetime.now(UTC).isoformat()
    return began if goes_on == page else None


def _remove_gone(brand: str, began: str) -> None:
    """Remove the reviews a full read did not bring back: hidden, spam or deleted since."""
    gone = [("store", f"eq.{store_for(brand)}"), ("read_at", f"lt.{began}")]
    removed = saving(lambda: products.client().delete_returning(REVIEW, gone))
    log.info("Creative %s: %d reviews no longer in Judge.me removed", brand, len(removed))


def _keep(brand: str, found: Iterable[Mapping[str, Any]]) -> int:
    stamp = datetime.now(UTC).isoformat()
    rows = {
        r["review_id"]: {"store": store_for(brand), **r, "read_at": stamp}
        for raw in found
        if (r := clean(raw))
    }
    saving(
        lambda: products.client().upsert(REVIEW, list(rows.values()), on_conflict="store,review_id")
    )
    return len(rows)


def kept(brand: str, columns: str) -> list[Row]:
    """Every kept review of the store, the last written first."""
    from .service import select_all

    params = [("select", columns), ("store", f"eq.{store_for(brand)}")]
    order = "written_at.desc.nullslast,review_id.desc"
    return list(saving(lambda: select_all(products.client(), REVIEW, params, order)))


def saving[T](call: Callable[[], T]) -> T:
    """A database call that says which file to run when the tables are missing."""
    try:
        return call()
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(MISSING) from e

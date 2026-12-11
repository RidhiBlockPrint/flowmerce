"""Creative Strategist > Competitor ads (owner, 10 Dec 2026; docs/plans/competitors.md): the team
logs competitors' ads by hand (no scraping) and sees them beside our own ad tags.

* One row per ad and brand of ours (flowmerce.creative_competitor_ad), with the competitor
  playbook's handoff fields: reference link, screenshot, 3-second hook (type and words), angle,
  proof, offer, CTA, format, product type, landing page, the day it was first seen running, a note.
* Hook type, format and product type use the same words as our own ad tags (taxonomy.py); the
  offer has its own short list. "Ours vs theirs" compares hook type and product type with every ad
  of ours that has tags (our tag table holds no format, so format and offer show competitors only).
* The competitors come from the shared list (flowmerce.competitor, edited on CRO > Competitors).

Error strategy: a save that cannot be used fails loudly (CompetitorAdError, naming the ad and
what to do): a link already logged for this brand, an unknown competitor, a tag not in the word
list, a date in the future. Database failures are raised as SupabaseError for the route to explain.
Nothing falls back quietly.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import taxonomy
from .config import store_for
from .screenshots import PATH

TABLE: Final = "creative_competitor_ad"
OUR_TAGS: Final = "creative_ad_tag"
FIELDS: Final = (
    "id,competitor_id,ad_link,screenshot_path,first_seen,hook_type,hook_text,angle,proof,offer,cta,"
    "format,category,landing_page,note,added_by,added_at,updated_at,"
    "competitor(name,playbook_group,kind)"
)
PAGE_SIZE: Final = 15
MAX_READ: Final = 5000  # rows read for the shares; far above a team's log
# field -> most characters
TEXTS: Final[dict[str, int]] = {
    "hook_text": 300,
    "angle": 300,
    "proof": 300,
    "cta": 100,
    "note": 1000,
}
COMPARED: Final = ("hook_type", "category")  # in our own tags too
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
MAX_LINK: Final = 1000


class CompetitorAdError(ValueError):
    """A competitor ad value that cannot be used; the message says what to do."""


# ------------------------------------------------------------------------------------- the page
def ads_view(brand: str, page: int, c: SupabaseClient) -> dict[str, Any]:
    """The tab in one answer: one page of the log (newest first) and ours-vs-theirs tag shares."""
    ids = store_ids(store_for(brand), c)
    log = c.select(
        TABLE,
        [("select", FIELDS), ("store_id", f"eq.{ids['store_id']}"), ("order", "added_at.desc")],
        count=True,
        offset=max(page, 0) * PAGE_SIZE,
        limit=PAGE_SIZE,
    )
    theirs = _rows(c, TABLE, "hook_type,offer,format,category", ids["store_id"])
    ours = _rows(c, OUR_TAGS, "hook_type,category", ids["store_id"])
    return {
        "brand": brand,
        "ads": log.rows,
        "total": log.total or 0,
        "page": max(page, 0),
        "page_size": PAGE_SIZE,
        "shares": {f: tag_shares(ours, theirs, f) for f in taxonomy.COMPETITOR_AD_FIELDS},
        "counts": {"ours": len(ours), "theirs": len(theirs)},
    }


def competitor_choices(brand: str, c: SupabaseClient) -> list[dict[str, Any]]:
    """Active competitors that compete with `brand`, for the Add form (loaded when it opens)."""
    rows = c.select(
        "competitor",
        [
            ("select", "id,name,playbook_group,kind"),
            ("active", "is.true"),
            ("competes_with", f"in.({brand},both)"),
            ("order", "name.asc"),
        ],
        limit=500,
    ).rows
    return list(rows)


def tag_shares(
    ours: list[dict[str, Any]], theirs: list[dict[str, Any]], field: str
) -> list[dict[str, Any]]:
    """Per tag value, the share of our tagged ads and of logged competitor ads that carry it (pure).
    Ours is None for a field our tags do not hold (offer, format). Untagged rows are not counted."""
    mine = Counter(r.get(field) for r in ours if r.get(field)) if field in COMPARED else None
    other = Counter(r.get(field) for r in theirs if r.get(field))
    mine_n = sum(mine.values()) if mine is not None else 0
    other_n = sum(other.values())
    values = sorted(
        set(other) | set(mine or {}),
        key=lambda v: (-(other[v] + (mine[v] if mine else 0)), v),
    )
    return [
        {
            "value": v,
            "theirs": other[v],
            "theirs_share": round(other[v] / other_n, 3) if other_n else 0.0,
            "ours": mine[v] if mine is not None else None,
            "ours_share": round(mine[v] / mine_n, 3) if mine is not None and mine_n else None,
        }
        for v in values
    ]


# ------------------------------------------------------------------------------------- saving
def add(
    brand: str, body: dict[str, Any], who: str, c: SupabaseClient, now: datetime
) -> dict[str, Any]:
    """Log one competitor ad for `brand`. The same link logged twice for a brand is refused, so
    pressing Save twice keeps one row."""
    store = store_for(brand)
    row = new_ad(body, store, now)
    stamp = now.astimezone(UTC).isoformat()
    row.update(store_ids(store, c), added_by=who, added_at=stamp, updated_at=stamp)
    try:
        return c.insert_returning(TABLE, row)
    except SupabaseError as e:
        raise _explained(e, row["ad_link"]) from None


def change(
    brand: str, ad_id: str, body: dict[str, Any], who: str, c: SupabaseClient, now: datetime
) -> dict[str, Any]:
    """Change the given fields of one logged ad of `brand`."""
    store = store_for(brand)
    if not _ID.fullmatch(ad_id):
        raise SupabaseError("not_found", f"No logged competitor ad with id {ad_id!r}.")
    values = ad_changes(body, store, now)
    if not values:
        raise CompetitorAdError("Nothing to change.")
    values["updated_at"] = now.astimezone(UTC).isoformat()
    filters = [("id", f"eq.{ad_id}"), ("store_id", f"eq.{store_ids(store, c)['store_id']}")]
    try:
        rows = c.update_returning(TABLE, filters, values)
    except SupabaseError as e:
        raise _explained(e, str(values.get("ad_link") or ad_id)) from None
    if not rows:
        raise SupabaseError("not_found", f"No logged competitor ad {ad_id} for {brand}.")
    return rows[0]


def new_ad(body: dict[str, Any], store: str, now: datetime) -> dict[str, Any]:
    """The checked columns of a new ad: the competitor and the ad's link are required."""
    row = ad_changes(body, store, now)
    if "competitor_id" not in row:
        raise CompetitorAdError("Choose the competitor whose ad this is.")
    if "ad_link" not in row:
        raise CompetitorAdError("Paste the ad's link (for example its Meta Ad Library page).")
    return row


def ad_changes(body: dict[str, Any], store: str, now: datetime) -> dict[str, Any]:
    """The checked columns among the given fields; empty tags and dates become null."""
    out: dict[str, Any] = {}
    if "competitor_id" in body:
        out["competitor_id"] = _competitor_id(body["competitor_id"])
    if "ad_link" in body:
        out["ad_link"] = _required_link(body["ad_link"], "ad's link")
    if "landing_page" in body:
        out["landing_page"] = _optional_link(body["landing_page"], "landing page")
    if "screenshot_path" in body:
        out["screenshot_path"] = _screenshot(body["screenshot_path"], store)
    if "first_seen" in body:
        out["first_seen"] = _first_seen(body["first_seen"], now)
    for name in taxonomy.COMPETITOR_AD_FIELDS:
        if name in body:
            out[name] = _tag(name, body[name])
    for name, most in TEXTS.items():
        if name in body:
            out[name] = _text(name, body[name], most)
    return out


# ------------------------------------------------------------------------------------- helpers
def store_ids(store: str, c: SupabaseClient) -> dict[str, str]:
    """The store's workspace and store ids (flowmerce.store), kept for the life of the process."""
    hit = _ids.get(store)
    if hit is not None:
        return hit
    rows = c.select("store", [("select", "id,workspace_id"), ("code", f"eq.{store}")], limit=1).rows
    if not rows:
        raise SupabaseError("not_found", f"Store {store} is not set up in the new database.")
    _ids[store] = {"workspace_id": str(rows[0]["workspace_id"]), "store_id": str(rows[0]["id"])}
    return _ids[store]


_ids: dict[str, dict[str, str]] = {}


def _rows(c: SupabaseClient, table: str, columns: str, store_id: str) -> list[dict[str, Any]]:
    params = [("select", columns), ("store_id", f"eq.{store_id}")]
    return list(c.select(table, params, limit=MAX_READ).rows)


def _explained(e: SupabaseError, what: str) -> Exception:
    if e.code == "23505":
        return CompetitorAdError(
            f"This ad is already in the log ({what[:80]}): open that one to change it."
        )
    if e.code == "23503":
        return CompetitorAdError("That competitor is not on the list any more: choose another.")
    return e


def _competitor_id(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not _ID.fullmatch(text):
        raise CompetitorAdError("Choose the competitor whose ad this is.")
    return text


def _required_link(value: Any, what: str) -> str:
    text = str(value or "").strip()
    if not text.startswith("https://") or len(text) > MAX_LINK or any(ch.isspace() for ch in text):
        raise CompetitorAdError(f"The {what} must be a web address starting with https://.")
    return text


def _optional_link(value: Any, what: str) -> str | None:
    return _required_link(value, what) if str(value or "").strip() else None


def _screenshot(value: Any, store: str) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    if not PATH.fullmatch(text) or not text.startswith(f"{store.lower()}/"):
        raise CompetitorAdError(
            "Add the screenshot again: this picture was not saved for this brand."
        )
    return text


def _first_seen(value: Any, now: datetime) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        day = date.fromisoformat(text) if _DAY.fullmatch(text) else None
    except ValueError:  # 2026-02-30 has the right shape but is no day
        day = None
    if day is None:
        raise CompetitorAdError("Give the day it started running as a real date.")
    # a day of slack: the team's own date may be ahead of UTC
    if day > now.astimezone(UTC).date() + timedelta(days=1):
        raise CompetitorAdError("The day it started running cannot be in the future.")
    return text


def _tag(name: str, value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return taxonomy.check_value(name, text, taxonomy.COMPETITOR_AD_FIELDS)
    except taxonomy.InvalidTagError as e:
        raise CompetitorAdError(str(e)) from None


def _text(name: str, value: Any, most: int) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > most:
        raise CompetitorAdError(
            f"The {name.replace('_', ' ')} is too long (at most {most} characters)."
        )
    return text

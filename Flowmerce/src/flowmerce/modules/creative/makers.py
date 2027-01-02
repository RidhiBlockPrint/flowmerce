"""Who made each ad: one team member per ad, for Creative > My creatives (owner, 14 Dec 2026).

The people are those in Settings → Team (`flowmerce.auth`), read through the sign-in table's own
helper (seo/accounts_store.py): a maker is picked from that list, never typed, so one person is
never split into two by a typo. Stored in `flowmerce.creative_ad_maker`
(new-database-sql/creative_makers.sql), one row per ad that has a maker; no row means "not set".
Its own table, not a column of the ad's tags: saving a maker must not mark Claude's tags as set by
hand. Claude's tagging never sets a maker.

Errors:
- loudly to the person: a save that cannot be stored (MakerError, naming the ad or person and
  what to do; a database refusal comes through as the database's own error);
- quietly, logged: the team list when the sign-in table is not set up or does not answer (the
  page says who made each ad cannot be shown; the figures still are), and the makers before
  creative_makers.sql has run (every ad "not set").
"""

from __future__ import annotations

import logging
import re
from collections.abc import Iterable
from typing import Any

from .config import store_for
from .products import client, require_live

log = logging.getLogger(__name__)

MAX_ADS = 200  # ads given a maker in one save
TABLE = "ad_maker"
# PostgREST's "no such table" and Postgres's own: creative_makers.sql has not been run.
MISSING_TABLE = ("PGRST205", "42P01")
AD_ID = re.compile(r"\d{1,30}")

Person = dict[str, Any]


class MakerError(ValueError):
    """A maker that cannot be saved, with a message for the person."""


def team(workspace_id: str | None) -> list[Person]:
    """The people of Settings → Team, by name: {"id", "name", "active", "deleted"}. Deleted
    people are kept for the ads they made. Empty, and logged, when the sign-in table is not set up
    here or does not answer."""
    from ..seo import accounts_store
    from ..seo.config import config

    if not (config.identity_url and config.identity_secret_key):
        log.info("Creative makers: the sign-in table is not set up here, so no team list.")
        return []
    params = {"select": "id,name,email,is_active", "order": "name.asc"}
    if workspace_id:
        params["workspace_id"] = f"eq.{workspace_id}"
    try:
        rows = accounts_store.read_rows("auth", params)
    except accounts_store.SignInTableError as exc:
        log.warning("Creative makers: could not read the team (%s).", exc)
        return []
    return [
        {
            "id": str(r["id"]),
            "name": str(r.get("name") or ""),
            "active": bool(r.get("is_active")),
            "deleted": accounts_store.is_deleted(r),
        }
        for r in rows
        if r.get("id")
    ]


def by_ad(brand: str) -> dict[str, str]:
    """Each ad's maker (the person's id), by ad id; empty, and logged, before
    creative_makers.sql has run."""
    from ..shipping.supabase import SupabaseError
    from .service import select_all

    try:
        rows = select_all(
            client(),
            TABLE,
            [("select", "ad_id,made_by"), ("store", f"eq.{store_for(brand)}")],
            "ad_id.asc",
        )
    except SupabaseError as exc:
        if exc.code not in MISSING_TABLE:
            raise
        log.info("Creative makers: no creative_ad_maker table yet (run creative_makers.sql).")
        return {}
    return {str(r["ad_id"]): str(r["made_by"]) for r in rows if r.get("made_by")}


def save(
    brand: str, ad_ids: object, person_id: str | None, people: list[Person], by: str
) -> dict[str, Any]:
    """Give these ads one maker, or none (`person_id` None or ""). The person must be active in
    Settings → Team, and every ad one of the brand's own. Saving the same again changes nothing."""
    from ..shipping.supabase import SupabaseError
    from .tagging import store_ads

    require_live("Saving who made an ad")
    ids = checked_ads(ad_ids)
    known = store_ads(brand, ad_ids=ids)
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise MakerError(f"Ad {unknown[0]} is not one of {brand}'s ads: reload the page.")
    maker = checked_person(person_id, people)
    store = store_for(brand)
    try:
        if maker is None:
            client().delete_returning(
                TABLE, [("ad_id", f"in.({','.join(ids)})"), ("store", f"eq.{store}")]
            )
        else:
            rows = [{"ad_id": i, "store": store, "made_by": maker, "updated_by": by} for i in ids]
            client().upsert(TABLE, rows, on_conflict="ad_id")
    except SupabaseError as exc:
        if exc.code in MISSING_TABLE:
            raise MakerError(
                "Who made each ad cannot be saved yet: run new-database-sql/creative_makers.sql "
                "in Supabase."
            ) from None
        raise
    log.info("Creative makers: %s ads of %s set to %s by %s", len(ids), brand, maker or "none", by)
    return {"adIds": ids, "madeBy": maker}


def checked_ads(ad_ids: object) -> list[str]:
    """The ad ids, once each, in the order given; at least one and at most MAX_ADS."""
    if isinstance(ad_ids, str) or not isinstance(ad_ids, Iterable):
        raise MakerError("Send the ads as a list of ad ids.")
    ids = list(dict.fromkeys(str(i).strip() for i in ad_ids))
    if not ids:
        raise MakerError("Choose at least one ad.")
    if len(ids) > MAX_ADS:
        raise MakerError(f"Set at most {MAX_ADS} ads at a time.")
    bad = next((i for i in ids if not AD_ID.fullmatch(i)), None)
    if bad is not None:
        raise MakerError(f"{bad!r} is not an ad id: use the ad's ID from Ads Manager.")
    return ids


def checked_person(person_id: str | None, people: list[Person]) -> str | None:
    """The person's id when they are active in Settings → Team; None for "not set"."""
    if not person_id:
        return None
    found = next((p for p in people if p["id"] == str(person_id)), None)
    if found is None or found.get("deleted"):
        raise MakerError("That person is not in Settings → Team: add them there first.")
    if not found["active"]:
        raise MakerError(
            f"{found['name']} is switched off in Settings → Team: switch them on first."
        )
    return str(found["id"])

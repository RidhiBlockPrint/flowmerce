"""Which Meta ads' creatives the hourly sync reads again (owner, 9 Dec 2026).

Reading every ad with its creative and a 600 px picture used 86% of Meta's hourly processing time
for Cotton Print Club's 1,050 ads (measured 9 Dec 2026), so the account kept hitting Meta's limit.
With ADS_LIGHT_CREATIVES on, an hourly round asks Meta for the cheap ad list (status, names,
creative id) and reads the full creative only for ads that are new to the database or on a
different creative than the saved one (Meta makes a new creative when an ad's picture, text or link
is edited). Every other ad keeps its saved creative; its status, name and ad set still come from the
list. The full round (about once a day) still reads every creative, because Meta's picture links
expire 1.3 to 4.5 days after they are read (measured 9 Dec 2026) and paused ads are shown too.

Errors: nothing is caught here. A Meta failure stops the run as before (the sync logs it and tries
again next round); a database failure fails loudly as before.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .meta import ad_copy, ad_row

PLACEHOLDER = "ad:"  # creative key the database gives an ad saved without a creative id


def ads_to_read(listed: list[dict[str, Any]], saved: dict[str, dict[str, Any]]) -> list[str]:
    """Ids of the listed ads whose full creative must be read: new to the database, or on a
    different creative than the saved one."""
    return [
        str(a["id"])
        for a in listed
        if str(a["id"]) not in saved or _creative_id(a) != _saved_creative_id(saved[str(a["id"])])
    ]


def light_row(
    key: str, listed: dict[str, Any], saved: dict[str, Any], now: datetime
) -> dict[str, Any]:
    """An ad row from the cheap list: fresh status, name and ad set; the post link from the saved
    copy (the database overwrites it). Picture, format and copy are left out, so the database keeps
    the saved ones."""
    return {
        "id": str(listed["id"]),
        "account_key": key,
        "campaign_id": str(listed.get("campaign_id") or ""),
        "ad_set_id": str(listed.get("adset_id") or ""),
        "name": str(listed.get("name") or ""),
        "status": str(listed.get("effective_status") or ""),
        "created_time": listed.get("created_time"),
        "creative_id": _creative_id(listed),
        "post_id": saved.get("post_id"),
        "synced_at": now.isoformat(),
    }


def full_rows(key: str, ads: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """Ad rows with their creative and copy, as the sync has always saved them."""
    return [{**ad_row(key, a), **ad_copy(a), "synced_at": now.isoformat()} for a in ads]


def _creative_id(listed: dict[str, Any]) -> str | None:
    cid = (listed.get("creative") or {}).get("id")
    return str(cid) if cid else None


def _saved_creative_id(saved: dict[str, Any]) -> str | None:
    cid = saved.get("creative_id")
    return None if not cid or str(cid).startswith(PLACEHOLDER) else str(cid)

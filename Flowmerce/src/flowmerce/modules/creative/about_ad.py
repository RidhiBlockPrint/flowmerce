"""One ad's own details and its campaign's, for the dropdown on Video hooks (owner, 4 Dec 2026).

Read only when somebody opens an ad, from what the Ads module already keeps: the account's campaigns
and ad sets (`ads.data.structure`) and the period's ad-day rows (`service._rows`). Meta is not
asked, no Claude call, nothing is written.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from . import service
from .config import creative_config
from .products import NotFoundError


def _money(rows: list[dict[str, Any]]) -> dict[str, Any]:
    spend = sum(float(r.get("spend") or 0) for r in rows)
    value = sum(float(r.get("purchase_value") or 0) for r in rows)
    return {
        "spend": round(spend, 2),
        "value": round(value, 2),
        "roas": round(value / spend, 2) if spend else None,
        "purchases": round(sum(float(r.get("purchases") or 0) for r in rows)),
    }


def _group(row: dict[str, Any] | None) -> dict[str, Any] | None:
    """A campaign or an ad set as the dropdown shows it."""
    if row is None:
        return None
    budget = row.get("daily_budget")
    return {
        "name": row.get("name") or "",
        "status": row.get("status") or "",
        "dailyBudget": float(budget) if budget is not None else None,
    }


def details(brand: str, ad_id: str, since: date | None, until: date | None) -> dict[str, Any]:
    """The ad, its ad set and its campaign, with the figures of the period (the default one when no
    dates are given)."""
    from ..ads import data as ads_data

    if since is not None and until is not None:
        since, until = service._explicit_range(since, until)
    else:
        since, until = service._range(creative_config().insight_days)
    rows, source, currency = service._rows(brand, since, until)
    mine = [r for r in rows if r["ad_id"] == ad_id]
    if source == "demo" or not mine:
        raise NotFoundError("No figures for this ad in these dates.")
    kept = ads_data.structure(f"meta:{brand}")
    ad: dict[str, Any] = next((a for a in kept["ads"] if a["id"] == ad_id), {})
    campaign_id = ad.get("campaign_id") or ""
    campaign = next((c for c in kept["campaigns"] if c["id"] == campaign_id), None)
    ad_set = next((s for s in kept["ad_sets"] if s["id"] == ad.get("ad_set_id")), None)
    siblings = {a["id"] for a in kept["ads"] if campaign and a["campaign_id"] == campaign_id}
    theirs = [r for r in rows if r["ad_id"] in siblings]
    spent = {r["ad_id"] for r in theirs if float(r.get("spend") or 0) > 0}
    about = mine[0]
    return {
        "adId": ad_id,
        "currency": currency,
        "from": since.isoformat(),
        "to": until.isoformat(),
        "status": ad.get("status") or "",
        "createdAt": ad.get("created_time"),
        "headline": about.get("headline"),
        "primaryText": about.get("primary_text"),
        "linkUrl": about.get("link_url"),
        "figures": _money(mine),
        "adSet": _group(ad_set),
        "campaign": {
            **(_group(campaign) or {}),
            "objective": campaign.get("objective") or "",
            "ads": len(spent),
            "figures": _money(theirs),
        }
        if campaign
        else None,
    }

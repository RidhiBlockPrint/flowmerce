"""Losing ads in scaling campaigns, as a plain rule (owner, 10 Dec 2026, step 6 of the "Ridhi -
Media buyer action plan" sheet of 9 Dec 2026): ads in scaling (CBO) campaigns that spent
LOSER_SPEND_7D or more in 7 days at a ROAS under LOSER_ROAS_7D. Turn the ad off, never the
campaign. No database, no network: Ads > Today (today_service.py) hands in the ad rows of the last
7 days (service._ads) and shows each as a Stop card. The plan's other steps were pages of their
own, deleted on 11 Dec 2026 when Today replaced them.

Errors: nothing here fails.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from . import metrics

# Owner, 10 Dec 2026: the sheet's three losing ads spent $764 to $4.0k in 7 days at ROAS 1.18 to
# 1.30; this catches all three and leaves ads that are merely below target.
LOSER_SPEND_7D = 500.0
LOSER_ROAS_7D = 1.5
# The sheet's own advice for a scaling campaign that loses an ad with no winner beside it.
CBO_BUDGET_CUT = "15-20%"


def is_losing(a: dict[str, Any]) -> bool:
    """A live ad in a scaling campaign that spent LOSER_SPEND_7D or more in 7 days at a ROAS under
    LOSER_ROAS_7D. An ad with its own rule (Ads > Rules, for specific ads) is judged by that rule
    only, and a proven winner stops only after two weak weeks: when its verdict keeps it running,
    this line does not stop it (owner, 18 Dec 2026)."""
    if a.get("verdict") != "stop" and (a.get("own_rules") or _proven_winner(a)):
        return False
    return (
        a["_ctype"] == "cbo"
        and a["status"] == "ACTIVE"
        and a["spend_7d"] >= LOSER_SPEND_7D
        and (a["roas_7d"] or 0) < LOSER_ROAS_7D
    )


def _proven_winner(a: dict[str, Any]) -> bool:
    return "_rules" in a and metrics.is_proven_winner(a["_life"], a["_rules"])


def losing_ads(
    rows: Iterable[dict[str, Any]], win_roas: float, test_spend: float
) -> list[dict[str, Any]]:
    """The losing ads, the most money lost first, each with what to do with its campaign: keep the
    budget when a winner in the same campaign can take the spend, else lower it."""
    rows = list(rows)
    out = []
    for a in sorted(filter(is_losing, rows), key=lambda a: -a["spend_7d"]):
        taker = _best_winner_beside(a, rows, win_roas, test_spend)
        out.append(
            {
                "item_id": f"stop:{a['id']}",
                "id": a["id"],
                "name": a["name"],
                "campaign": a["campaign"],
                "ad_set": a["ad_set"],
                "spend_7d": a["spend_7d"],
                "purchases_7d": a["purchases_7d"],
                "roas_7d": a["roas_7d"],
                "taker": taker["name"] if taker else None,
                "todo": _stop_words(taker),
            }
        )
    return out


def _best_winner_beside(
    a: dict[str, Any], rows: list[dict[str, Any]], win_roas: float, test_spend: float
) -> dict[str, Any] | None:
    """The live ad in the same campaign with the best 7-day ROAS at or above win_roas after at
    least the test spend, or None."""
    beside = [
        b
        for b in rows
        if b["campaign_id"] == a["campaign_id"]
        and b["id"] != a["id"]
        and b["status"] == "ACTIVE"
        and b["spend_7d"] >= test_spend
        and (b["roas_7d"] or 0) >= win_roas
    ]
    return max(beside, key=lambda b: b["roas_7d"] or 0, default=None)


def _stop_words(taker: dict[str, Any] | None) -> str:
    if taker:
        return (
            f"Turn this AD off. Keep the campaign budget: {taker['name']} (7-day ROAS "
            f"{taker['roas_7d']:.2f}) is in the same campaign and will take the spend."
        )
    return (
        f"Turn this AD off and lower the campaign's daily budget by {CBO_BUDGET_CUT}. Never pause "
        "the campaign itself."
    )

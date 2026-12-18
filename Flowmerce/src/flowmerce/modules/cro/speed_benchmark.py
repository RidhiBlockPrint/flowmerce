"""CRO > Site health, "Us against the benchmark" (owner, 18 Dec 2026;
docs/plans/cro-speed-benchmark.md): per speed figure our value, Google's limit, the best compared
competitor and our place among them, and which figure to fix first.

* Fair: our figures and the competitors' both come from Google's Chrome UX Report (real Chrome
  visits over 28 days, the 75th percentile). Ours is the daily read Site health already stores
  (speed_tests.py), theirs the weekly one of CRO > Competitors (competitor_speed.py). Shopify's own
  figures are never set beside a competitor's: they count every browser.
* Main figures: LCP, INP and CLS on phones and on computers, at most six. FCP and TTFB are judged
  against Google's limit only: no competitor figure is stored for them, and they are not in the
  "5 of 6" count.
* Place: 1 + the competitors strictly better than us, among those with a figure, so a tie shares
  the better place. CLS has none: 0.00 against 0.01 is nothing a shopper can see.

Error strategy: nothing here saves, so nothing fails loudly. Competitors switched off
(CRO_COMPETITORS) shows us against Google only, without a note; competitors that cannot be read do
the same with a note for the Updates drawer, and the reason goes to the log.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import competitor_speed
from .config import competitors_on
from .site_health import LIMITS, rating

log = logging.getLogger(__name__)

# the visitor report's device -> the competitor read's; phones first, where most visits are
DEVICES: Final[dict[str, str]] = {"mobile": "phone", "desktop": "desktop"}
MAIN: Final = ("lcp", "inp", "cls")
EXTRA: Final = ("fcp", "ttfb")
NO_PLACE: Final = ("cls",)

NOT_READ: Final = (
    "The competitors' speed figures could not be read, so our figures are shown against Google's "
    "benchmark only. The reason is in the server log."
)


def rivals(
    brand: str, now: datetime, together: competitor_speed.Together = competitor_speed.one_by_one
) -> tuple[list[dict[str, Any]] | None, str | None]:
    """(the compared competitors' newest figures, None) or (None, why not). None without a reason
    while CRO > Competitors is switched off. Never raises for a database failure."""
    if not competitors_on():
        return None, None
    try:
        return competitor_speed.kept_figures(brand, now, together), None
    except SupabaseError as e:
        log.warning("CRO speed benchmark: competitor speed for %s not read: %s", brand, e.message)
        return None, NOT_READ


def compare(
    field: dict[str, Any] | None, theirs: list[dict[str, Any]] | None
) -> dict[str, Any] | None:
    """The card's answer from our visitor report and the competitors' figures (pure): `rows` (main
    figures first, phones before computers), how many main figures are `good` `of` how many we
    have, the one to `fix` first, the devices Google has `no_data` for, the days covered, and how
    many `competitors` are compared (None when they were not read, 0 when none is ticked "compare
    speed"). None without a visitor report (Site health's notes already say why)."""
    if not field:
        return None
    reports = {d: r for d, r in field.items() if d in DEVICES and r.get("status") == "ok"}
    rows = [
        _row(device, m, reports[device], theirs or [])
        for group in (MAIN, EXTRA)
        for device in DEVICES
        if device in reports
        for m in group
    ]
    judged = [r for r in rows if r["main"] and r["us"] is not None]
    return {
        "rows": rows,
        "good": sum(r["rating"] == "good" for r in judged),
        "of": len(judged),
        "fix": fix_first(judged),
        "no_data": [d for d in DEVICES if d not in reports],
        "period": next((reports[d]["period"] for d in DEVICES if d in reports), None),
        "competitors": None if theirs is None else len(theirs),
        "competitors_to": max((t["to"] for t in theirs or [] if t["to"]), default=None),
    }


def _row(
    device: str, metric: str, report: dict[str, Any], theirs: list[dict[str, Any]]
) -> dict[str, Any]:
    """One figure: ours, Google's rating of it, the best competitor and our place."""
    ours = report.get(metric) or {}
    us = ours.get("p75")
    known = [
        (t["name"], t[DEVICES[device]][metric])
        for t in theirs
        if metric in MAIN and t[DEVICES[device]][metric] is not None
    ]
    best = min((v for _, v in known), default=None)
    placed = us is not None and known and metric not in NO_PLACE
    return {
        "device": device,
        "key": metric,
        "main": metric in MAIN,
        "us": us,
        "rating": rating(metric, us),
        "good_share": ours.get("good_share"),
        "best": best,
        "best_names": [name for name, v in known if v == best],
        "place": 1 + sum(v < us for _, v in known) if placed else None,
        "place_of": 1 + len(known) if placed else None,
    }


def fix_first(judged: list[dict[str, Any]]) -> dict[str, str] | None:
    """Which main figure to fix first, as {device, key}: a poor one before one that needs work, then
    phones before computers, then the one furthest over Google's limit; None when all are good."""
    over = [r for r in judged if r["rating"] != "good"]
    if not over:
        return None
    order = list(DEVICES)
    first = min(
        over,
        key=lambda r: (
            r["rating"] != "poor",
            order.index(r["device"]),
            -r["us"] / LIMITS[r["key"]][0],
        ),
    )
    return {"device": first["device"], "key": first["key"]}

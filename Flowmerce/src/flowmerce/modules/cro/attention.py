"""CRO Page attention (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md part 1):
per landing page and device, how visitors behave on it in Microsoft Clarity's figures, worst first.
Built only from the Clarity rows behaviour.py already stores each day: no call to Clarity here.

Per page and device over the last DAYS stored days: Clarity's visits, the share of visits with a
rage click, a dead click, a quick back and a script error (each out of the visits Clarity counted
for that problem, as Drop points counts them), the average scroll depth and Clarity's time on page
and active time. Whether Clarity's totalTime and activeTime are averages per visit is not
documented; they are treated as averages, as clarity.py does. Pages with fewer than MIN_VISITS
visits are not ranked (a share of a handful of visits says little); they are only counted.

The "Open in Clarity" links (part 2): Clarity documents no link that opens one page's heatmap or
recordings (checked 11 Dec 2026), so each link opens the project's heatmaps or recordings page and
the screen copies the page's address for Clarity's URL box. Needs <BRAND>_CLARITY_PROJECT_ID.

Error strategy: nothing fails loudly (it only reads stored rows). An old database or a failed read
gives no pages and a note for the Updates drawer, logged; no rows gives a note saying the daily
Clarity read has stored nothing for these days.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from ..seo.config import config
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import clarity, data
from . import drop_points as dp
from .behaviour import BEHAVIOUR_TABLE, stored_day
from .config import cro_client, is_new_db
from .drop_cards import CLARITY_DEVICE

log = logging.getLogger(__name__)

DAYS = 7  # stored Clarity days shown (Clarity has figures from 7 Dec 2026)
MIN_VISITS = 30  # Clarity visits over the days before a page is ranked
SHOWN = 50  # pages listed at most (worst first)
READ_PAGES = 6  # 1,000 rows each; a week is about 2,500 rows (page, page x device)
# A unique order (the table's key, with source and channel fixed), so paging never repeats or
# skips a row; newest first, so a cut drops the oldest days.
ORDER = "window_start.desc,page_url.asc,device.asc"
DEVICES = ("all", "mobile", "desktop", "tablet")
# Ranked on these (a visitor stuck or leaving); script errors are shown but mostly come from apps
# and tracking tags, so they do not rank a page.
RANKED_BY = ("rage_clicks", "dead_clicks", "quick_backs")
PROJECT_ID = re.compile(r"^[a-z0-9]{6,20}$")
CLARITY_HOME = "https://clarity.microsoft.com/projects/view/"
# Only the Clarity blocks this screen uses, so a week of rows stays small.
SELECT = (
    "window_start,window_end,page_path,device,"
    "Traffic:metrics->Traffic,ScrollDepth:metrics->ScrollDepth,"
    "EngagementTime:metrics->EngagementTime,RageClickCount:metrics->RageClickCount,"
    "DeadClickCount:metrics->DeadClickCount,QuickbackClick:metrics->QuickbackClick,"
    "ScriptErrorCount:metrics->ScriptErrorCount"
)
BLOCKS = (
    "Traffic",
    "ScrollDepth",
    "EngagementTime",
    "RageClickCount",
    "DeadClickCount",
    "QuickbackClick",
    "ScriptErrorCount",
)


def figures(rows: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """One page and device over the rows: visits, each problem's share (went / of / rate), scroll
    depth (%) and time on page and active time (s, weighted by visits) (pure)."""
    rows = list(rows)
    visits = 0.0
    time = active = timed = 0.0
    for r in rows:
        m = r.get("metrics") or {}
        seen = float((m.get("Traffic") or {}).get("totalSessionCount") or 0)
        visits += seen
        t = m.get("EngagementTime") or {}
        if seen > 0 and t.get("totalTime") is not None:
            time += float(t["totalTime"]) * seen
            active += float(t.get("activeTime") or 0) * seen
            timed += seen
    shares = dp.clarity_shares(rows)
    return {
        "visits": int(visits),
        "problems": {
            k: {"went": s.went, "of": s.of, "rate": round(s.went / s.of, 4) if s.of else None}
            for k, s in shares.items()
        },
        "scroll": dp.scroll_depth(rows),
        "time_s": round(time / timed, 1) if timed else None,
        "active_s": round(active / timed, 1) if timed else None,
    }


def worst(page: dict[str, Any]) -> float:
    """The page's worst share of visits with a rage click, a dead click or a quick back (0 when it
    has none) (pure)."""
    probs = page["devices"]["all"]["problems"]
    return max((probs[k]["rate"] or 0.0) for k in RANKED_BY)


def rank(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The pages, worst first, each with its figures for all devices together and per device; pages
    with fewer than MIN_VISITS visits are only counted (`too_few`) (pure). A row's device is
    Clarity's ('Mobile', 'PC', 'Tablet'); 'all' is the row not split by device; other devices
    ('Email', ...) are left out."""
    by_page: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in rows:
        raw = str(r.get("device") or "all")
        device = "all" if raw == "all" else CLARITY_DEVICE.get(raw.lower())
        if device is None:
            continue
        by_page.setdefault(str(r["page_path"]), {}).setdefault(device, []).append(r)
    pages: list[dict[str, Any]] = []
    too_few = 0
    for path, devices in by_page.items():
        page: dict[str, Any] = {
            "path": path,
            "devices": {d: figures(devices.get(d, [])) for d in DEVICES},
        }
        if page["devices"]["all"]["visits"] < MIN_VISITS:
            too_few += 1
            continue
        pages.append(page)
    pages.sort(key=lambda p: (-worst(p), -p["devices"]["all"]["visits"], p["path"]))
    return {"pages": pages[:SHOWN], "more": max(0, len(pages) - SHOWN), "too_few": too_few}


def as_row(got: dict[str, Any]) -> dict[str, Any]:
    """A row read with SELECT, with its Clarity blocks back under `metrics` (pure)."""
    return {
        **{k: got.get(k) for k in ("window_start", "window_end", "page_path", "device")},
        "metrics": {b: got.get(b) or {} for b in BLOCKS},
    }


def stored(store_id: str, today: date, c: SupabaseClient) -> list[dict[str, Any]]:
    """The store's Clarity page rows (whole-page channel) whose day is one of the DAYS days before
    `today`, 1,000 at a time. Raises SupabaseError."""
    first = today - timedelta(days=DAYS)
    params = [
        ("select", SELECT),
        ("store_id", f"eq.{store_id}"),
        ("source", "eq.clarity"),
        ("channel", "eq.all"),
        ("window_end", f"gt.{first.isoformat()}"),
        ("order", ORDER),
    ]
    out: list[dict[str, Any]] = []
    for n in range(READ_PAGES):
        got = c.select(BEHAVIOUR_TABLE, params, offset=n * 1000, limit=1000).rows
        out.extend(as_row(g) for g in got)
        if len(got) < 1000:
            break
    else:
        log.warning(
            "CRO Page attention: %s has over %s stored Clarity rows in %s days; the oldest are "
            "left out",
            store_id,
            READ_PAGES * 1000,
            DAYS,
        )
    return [r for r in out if first <= stored_day(r) < today]


def project_links(brand: str) -> dict[str, str] | None:
    """The brand's Clarity heatmaps and recordings pages from <BRAND>_CLARITY_PROJECT_ID; None when
    it is not set or not a Clarity project id (pure apart from reading the setting)."""
    prefix = clarity.BRAND_PREFIX.get(brand)
    raw = (os.environ.get(f"{prefix}_CLARITY_PROJECT_ID") or "").strip().lower() if prefix else ""
    if not PROJECT_ID.match(raw):
        return None
    return {
        "heatmaps": f"{CLARITY_HOME}{raw}/heatmaps",
        "recordings": f"{CLARITY_HOME}{raw}/impressions",
    }


def link_info(brand: str) -> dict[str, Any]:
    """What a screen needs for the Open in Clarity links: the project's pages (`clarity`, None
    without a project id) and the store's web address (`home`) for the copied page address."""
    b = config.brands.get(brand)
    return {"clarity": project_links(brand), "home": clarity.web_address(b) if b else ""}


def for_tab(brand: str, store: str, today: date) -> dict[str, Any]:
    """The Page attention view: days shown, ranked pages, the store's web address (for the copied
    page address), the Clarity links and `notes` for the Updates drawer. Never raises."""
    out: dict[str, Any] = {
        "days": DAYS,
        "min_visits": MIN_VISITS,
        "pages": [],
        "more": 0,
        "too_few": 0,
        "from": None,
        "to": None,
        **link_info(brand),
        "notes": {},
    }
    try:
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["clarity"] = "Page attention needs the new database."
            return out
        rows = stored(data.store_row(store, c)["id"], today, c)
    except SupabaseError as e:
        log.warning("CRO Page attention: stored Clarity rows for %s not read: %s", store, e.message)
        out["notes"]["clarity"] = f"Clarity's stored figures could not be read: {e.message[:200]}."
        return out
    if not rows:
        out["notes"]["clarity"] = (
            f"Clarity has no stored figures for the last {DAYS} days. They are read once a day "
            "where the background jobs run (CRO_CLARITY_READ); the reason for a failed read is in "
            "the server log."
        )
        return out
    days = sorted({stored_day(r) for r in rows})
    out.update(rank(rows))
    out.update({"from": days[0].isoformat(), "to": days[-1].isoformat()})
    if not out["clarity"]:
        out["notes"]["links"] = (
            "The Open in Clarity links need the store's Clarity project id "
            f"({clarity.BRAND_PREFIX.get(brand, '')}_CLARITY_PROJECT_ID in .env; Clarity > "
            "Settings > Overview)."
        )
    return out

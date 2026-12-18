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

Got worse / Got better (manager's request of 17 Dec 2026; docs/plans/cro-attention-changes.md):
the 7 calendar days before today against the 7 before those, read at once (one 14-day read split by
stored day). Per page and device, each of quick backs, rage clicks and dead clicks is judged with a
two-proportion test (checkout_why.chance) corrected for the tests made within that device view
(basket_stats.corrected): a figure needs MIN_VISITS sessions in its own base in both weeks. A week
is compared only with at least MIN_DAYS stored days (owner: 5 of 7). The answer is kept per store
(`kept_for_tab`): for the store's day once yesterday's Clarity read is stored, otherwise one hour,
because the shared page answers are forgotten at every order sync.

Error strategy: nothing fails loudly (it only reads stored rows). An old database or a failed read
gives no pages and a note for the Updates drawer, logged; no rows gives a note saying the daily
Clarity read has stored nothing for these days. Too few stored days for the week before: the week
is shown alone, as before, and `compare.on` is false with the day comparisons start.
"""

from __future__ import annotations

import logging
import math
import os
import re
import threading
import time
from collections.abc import Callable, Iterable
from datetime import date, timedelta
from typing import Any

from ..seo.config import config
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import clarity, data
from . import drop_points as dp
from .basket_stats import corrected
from .behaviour import BEHAVIOUR_TABLE, stored_day
from .checkout_why import chance
from .config import cro_client, is_new_db
from .drop_cards import CLARITY_DEVICE

log = logging.getLogger(__name__)

DAYS = 7  # stored Clarity days shown (Clarity has figures from 7 Dec 2026)
MIN_VISITS = 30  # Clarity visits over the days before a page is ranked
SHOWN = 50  # pages listed at most (worst first)
READ_PAGES = 8  # 1,000 rows each; a week is about 2,500 rows (page, page x device), two about 5,000
MIN_DAYS = 5  # stored days each week needs before the weeks are compared (owner, 17 Dec 2026)
CHANCE = 0.05  # a change counts beyond this chance, after the correction
KEEP_SECONDS = 3600.0  # an answer made before yesterday's Clarity read is stored is kept 1 hour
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


def by_page(rows: Iterable[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    """The rows per page and our device. A row's device is Clarity's ('Mobile', 'PC', 'Tablet');
    'all' is the row not split by device; other devices ('Email', ...) are left out (pure)."""
    out: dict[str, dict[str, list[dict[str, Any]]]] = {}
    for r in rows:
        raw = str(r.get("device") or "all")
        device = "all" if raw == "all" else CLARITY_DEVICE.get(raw.lower())
        if device is None:
            continue
        out.setdefault(str(r["page_path"]), {}).setdefault(device, []).append(r)
    return out


def rank(
    rows: list[dict[str, Any]], before: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    """The pages, worst first, each with its figures for all devices together and per device; pages
    with fewer than MIN_VISITS visits are only counted (`too_few`) (pure).

    With `before` (the week before), each page also gets its figures that week (`before`) and the
    judged change per device (`change`, see judge); a page busy only the week before stays listed
    (`fewer_now`), after the others, so a page whose visits collapsed does not vanish. `counts`
    holds, per device, the pages that got worse or better, worked out before the list is cut;
    pages that got worse or better are always listed."""
    now, old = by_page(rows), by_page(before or [])
    paths = set(now) | (set(old) if before is not None else set())
    pages: list[dict[str, Any]] = []
    too_few = 0
    for path in paths:
        page: dict[str, Any] = {
            "path": path,
            "devices": {d: figures(now.get(path, {}).get(d, [])) for d in DEVICES},
        }
        busy_now = page["devices"]["all"]["visits"] >= MIN_VISITS
        busy_before = False
        if before is not None:
            page["before"] = {d: figures(old.get(path, {}).get(d, [])) for d in DEVICES}
            busy_before = page["before"]["all"]["visits"] >= MIN_VISITS
            page["fewer_now"] = not busy_now
        if not busy_now and not busy_before:
            too_few += path in now
            continue
        pages.append(page)
    counts = judge(pages) if before is not None else None
    pages.sort(
        key=lambda p: (
            bool(p.get("fewer_now")),
            -worst(p),
            -p["devices"]["all"]["visits"],
            p["path"],
        )
    )
    shown = [p for n, p in enumerate(pages) if n < SHOWN or changed(p)]
    return {
        "pages": shown,
        "more": len(pages) - len(shown),
        "too_few": too_few,
        "counts": counts,
    }


def changed(page: dict[str, Any]) -> bool:
    """Whether the page got worse or better on any device (pure)."""
    return any(c["verdict"] in ("worse", "better") for c in (page.get("change") or {}).values())


def judge(pages: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    """Set each page's `change` per device and return, per device, how many pages got worse and
    better (pure apart from setting `change`).

    Per device view, each of RANKED_BY with MIN_VISITS sessions in its own base in both weeks is
    tested (checkout_why.chance) and the chances corrected for the tests in that view
    (basket_stats.corrected; a figure with none in either week is "same" and not counted):
    "worse" or "better" beyond CHANCE, else "same"; "too_few" when not tested. A page's verdict on
    a device: "worse" when any figure got worse, "better" when any got better, "same" when any was
    tested, "new" with sessions this week and none the week before, else "too_few"."""
    counts: dict[str, dict[str, int]] = {}
    for d in DEVICES:
        tests: list[tuple[dict[str, Any], str, float]] = []
        results: dict[tuple[str, str], str] = {}
        for p in pages:
            now, old = p["devices"][d]["problems"], p["before"][d]["problems"]
            for k in RANKED_BY:
                a, b = now[k], old[k]
                if a["of"] < MIN_VISITS or b["of"] < MIN_VISITS:
                    continue
                if a["went"] == 0 and b["went"] == 0:
                    results[(p["path"], k)] = "same"  # none either week: nothing to test
                    continue
                tests.append((p, k, chance(a["went"], a["of"], b["went"], b["of"])))
        for (p, k, _), c in zip(tests, corrected([t[2] for t in tests]), strict=True):
            a, b = p["devices"][d]["problems"][k], p["before"][d]["problems"][k]
            up = a["went"] / a["of"] > b["went"] / b["of"]
            results[(p["path"], k)] = ("worse" if up else "better") if c < CHANCE else "same"
        counts[d] = {"worse": 0, "better": 0}
        for p in pages:
            per = {k: results.get((p["path"], k), "too_few") for k in RANKED_BY}
            if "worse" in per.values():
                verdict = "worse"
            elif "better" in per.values():
                verdict = "better"
            elif "same" in per.values():
                verdict = "same"
            elif p["devices"][d]["visits"] > 0 and p["before"][d]["visits"] == 0:
                verdict = "new"
            else:
                verdict = "too_few"
            p.setdefault("change", {})[d] = {"verdict": verdict, "problems": per}
            if verdict in counts[d]:
                counts[d][verdict] += 1
    return counts


def weeks(today: date) -> tuple[tuple[date, date], tuple[date, date]]:
    """(this week, the week before) as (first, last) days: the 7 calendar days before today and the
    7 before those (pure)."""
    this = (today - timedelta(days=DAYS), today - timedelta(days=1))
    return this, (today - timedelta(days=2 * DAYS), today - timedelta(days=DAYS + 1))


def week_info(days: set[date], first: date, last: date) -> dict[str, Any]:
    """One week's days for the screen: its first and last day, how many were stored and the ones
    missing (pure)."""
    all_days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
    return {
        "from": first.isoformat(),
        "to": last.isoformat(),
        "days": sum(1 for d in all_days if d in days),
        "missing": [d.isoformat() for d in all_days if d not in days],
    }


def read_days(rows: Iterable[dict[str, Any]]) -> set[date]:
    """The days whose Clarity reads are both stored: the whole-page rows (device 'all') and the
    per-device rows. A day with only one of them (a first partial read, a read still to be retried)
    does not count towards MIN_DAYS and is named as not read yet (pure)."""
    whole: set[date] = set()
    split: set[date] = set()
    for r in rows:
        (whole if str(r.get("device") or "all") == "all" else split).add(stored_day(r))
    return whole & split


def starts_on(days: set[date], today: date) -> str | None:
    """The day the weeks are first compared, when the stored days only began within the last two
    weeks: the week before then holds MIN_DAYS days from the first stored day (pure). None when the
    days are older (a gap from missed reads, not a late start)."""
    if not days:
        return None
    begin = min(days) + timedelta(days=DAYS + MIN_DAYS)
    return begin.isoformat() if begin > today else None


def as_row(got: dict[str, Any]) -> dict[str, Any]:
    """A row read with SELECT, with its Clarity blocks back under `metrics` (pure)."""
    return {
        **{k: got.get(k) for k in ("window_start", "window_end", "page_path", "device")},
        "metrics": {b: got.get(b) or {} for b in BLOCKS},
    }


def stored(
    store_id: str, today: date, c: SupabaseClient, days: int = DAYS
) -> list[dict[str, Any]]:
    """The store's Clarity page rows (whole-page channel) whose day is one of the `days` days before
    `today`, 1,000 at a time. When the read is cut (over READ_PAGES pages), its oldest day is only
    partly read (newest first), so that day is dropped whole. Raises SupabaseError."""
    first = today - timedelta(days=days)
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
            "CRO Page attention: %s has over %s stored Clarity rows in %s days; the oldest day "
            "read is left out",
            store_id,
            READ_PAGES * 1000,
            days,
        )
        if out:
            oldest = min(stored_day(r) for r in out)
            out = [r for r in out if stored_day(r) != oldest]
    return [r for r in out if first <= stored_day(r) < today]


def one_window_a_day(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rows with one Clarity read per day, page and device: when a read retried late lands a
    second window on the same day (`stored_day` takes the window's middle), the window that starts
    earlier is kept for that page and device, and the other is left out and logged (pure apart from
    the log). Per page and device, not per day: the whole-page and per-device reads are saved
    separately, and a failed one is retried alone later that day with its own window (CPC, 14 Dec:
    devices at 07:03 UTC, whole pages at 07:22)."""

    def key(r: dict[str, Any]) -> tuple[date, str, str]:
        return stored_day(r), str(r.get("page_path")), str(r.get("device") or "all")

    first: dict[tuple[date, str, str], str] = {}
    for r in rows:
        k, start = key(r), str(r.get("window_start") or "")
        if k not in first or start < first[k]:
            first[k] = start
    kept = [r for r in rows if str(r.get("window_start") or "") == first[key(r)]]
    if len(kept) != len(rows):
        log.warning(
            "CRO Page attention: %s rows of a second Clarity read on the same day left out",
            len(rows) - len(kept),
        )
    return kept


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
        "counts": None,
        "compare": None,
        **link_info(brand),
        "notes": {},
    }
    try:
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["clarity"] = "Page attention needs the new database."
            return out
        read = one_window_a_day(stored(data.store_row(store, c)["id"], today, c, 2 * DAYS))
    except SupabaseError as e:
        log.warning("CRO Page attention: stored Clarity rows for %s not read: %s", store, e.message)
        out["notes"]["clarity"] = f"Clarity's stored figures could not be read: {e.message[:200]}."
        return out
    (this_first, this_last), (old_first, old_last) = weeks(today)
    rows = [r for r in read if this_first <= stored_day(r) <= this_last]
    before = [r for r in read if old_first <= stored_day(r) <= old_last]
    if not rows:
        out["notes"]["clarity"] = (
            f"Clarity has no stored figures for the last {DAYS} days. They are read once a day "
            "where the background jobs run (CRO_CLARITY_READ); the reason for a failed read is in "
            "the server log."
        )
        return out
    days = sorted({stored_day(r) for r in rows})
    this_days, old_days = read_days(rows), read_days(before)
    on = len(this_days) >= MIN_DAYS and len(old_days) >= MIN_DAYS
    out.update(rank(rows, before if on else None))
    out.update({"from": days[0].isoformat(), "to": days[-1].isoformat()})
    out["compare"] = {
        "on": on,
        "min_days": MIN_DAYS,
        "this": week_info(this_days, this_first, this_last),
        "before": week_info(old_days, old_first, old_last),
        "starts": None if on else starts_on(this_days | old_days, today),
    }
    if not out["clarity"]:
        out["notes"]["links"] = (
            "The Open in Clarity links need the store's Clarity project id "
            f"({clarity.BRAND_PREFIX.get(brand, '')}_CLARITY_PROJECT_ID in .env; Clarity > "
            "Settings > Overview)."
        )
    return out

# ---------------------------------------------------------------------------- kept per store
_kept: dict[str, tuple[str, float, dict[str, Any]]] = {}  # store -> (store day, until, answer)
_kept_lock = threading.Lock()
_build_locks: dict[str, threading.Lock] = {}  # one 14-day read at a time per store


def kept_for_tab(
    brand: str,
    store: str,
    today: date,
    clock: Callable[[], float] = time.monotonic,
    build: Callable[[str, str, date], dict[str, Any]] = for_tab,
) -> dict[str, Any]:
    """for_tab, kept per store: for the rest of the store's day once yesterday's Clarity read is
    stored, whole pages and devices both (nothing else changes the rows that day), otherwise
    KEEP_SECONDS, so the morning read or a retried part of it shows within the hour. An answer with
    a `clarity` note (failed read, no rows) is not kept. Two opens at once read once: the second
    waits for the first. Kept here, not in data.recent, because those are forgotten at every order
    sync."""
    day = today.isoformat()

    def kept() -> dict[str, Any] | None:
        with _kept_lock:
            hit = _kept.get(store)
            return hit[2] if hit and hit[0] == day and clock() < hit[1] else None

    got = kept()
    if got is not None:
        return got
    with _kept_lock:
        lock = _build_locks.setdefault(store, threading.Lock())
    with lock:
        got = kept()
        if got is not None:
            return got
        out = build(brand, store, today)
        if "clarity" not in out["notes"]:
            yesterday = (today - timedelta(days=1)).isoformat()
            week: dict[str, Any] | None = (out.get("compare") or {}).get("this")
            landed = bool(
                week is not None and week["to"] == yesterday and yesterday not in week["missing"]
            )
            until = math.inf if landed else clock() + KEEP_SECONDS
            with _kept_lock:
                _kept[store] = (day, until, out)
    return out


def forget_kept() -> None:
    """Drop the kept answers (tests)."""
    with _kept_lock:
        _kept.clear()

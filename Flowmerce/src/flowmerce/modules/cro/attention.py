"""CRO Page attention (owner, managers' meeting of 10 Dec 2026; docs/plans/cro-journey.md part 1):
per landing page and device, how visitors behave on it in Microsoft Clarity's figures.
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

Similar pages (owner, 25 Dec 2026: "understood in 5 seconds"; docs/plans/cro-attention-simple.md): a
page is also set beside the other pages like it (`beside`). People come straight back from a
product list far more often than from a product page (about 20% against 4%), so quick backs are
compared within a kind (PAGE_KINDS); rage and dead clicks, rare on every page, against all other
pages. "clear" needs CHANCE after the same correction, MIN_WENT visits with the problem,
MIN_GAP more than the others together and than the middle one of them (one busy page must not set
what is normal), and MIN_OTHERS other pages, so a page is named only for a difference worth opening
it for. `totals` add every page read, quiet ones too: a visitor counts once on each page seen.

Any dates (owner, 25 Dec 2026: the calendar and "Compare to" on this page): up to MAX_DAYS days
against the days picked to compare with, or against none. Each side then needs the same share of its
days stored as the week does (min_days: 5 of 7, rounded up). The last 7 days against the 7 before
stay the page's opening view, kept as above; other dates are kept KEEP_SECONDS, PICKED_KEPT at most.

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
from statistics import median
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
from .kept import Kept

log = logging.getLogger(__name__)

Days = tuple[date, date]

DAYS = 7  # stored Clarity days shown when the page opens (Clarity has figures from 7 Dec 2026)
MIN_VISITS = 30  # Clarity visits over the days before a page is judged
SHOWN = 50  # pages listed at most (busiest first)
READ_PAGES = 8  # 1,000 rows each; a week is about 2,500 rows (page, page x device), two about 5,000
MAX_DAYS = 31  # days a person can pick at once (31 against 31 is about 22,000 rows)
ROWS_A_DAY = 600  # a store's most rows a day the read allows for (Ridhi stores about 360)
PICKED_KEPT = 6  # answers for picked dates kept (each about 50-150 KB)
MIN_DAYS = 5  # stored days each week needs before the weeks are compared (owner, 17 Dec 2026)
CHANCE = 0.05  # a change counts beyond this chance, after the correction
KEEP_SECONDS = 3600.0  # an answer made before yesterday's Clarity read is stored is kept 1 hour
# A unique order (the table's key, with source and channel fixed), so paging never repeats or
# skips a row; newest first, so a cut drops the oldest days.
ORDER = "window_start.desc,page_url.asc,device.asc"
DEVICES = ("all", "mobile", "desktop", "tablet")
# Judged on these (a visitor stuck or leaving); script errors are shown but mostly come from apps
# and tracking tags, so they never name a page.
RANKED_BY = ("rage_clicks", "dead_clicks", "quick_backs")
# A page set beside the pages like it: which kinds are compared among themselves, and when a
# difference is worth naming the page for (see the header).
PAGE_KINDS = ("list", "product")
MIN_WENT = 5
MIN_GAP = 0.05
MIN_OTHERS = 3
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


def page_kind(path: str) -> str:
    """'product' (a product page, also inside a collection's address), 'list' (a collection or the
    search results: a list of products), 'home', else 'other' (also the index of collections)
    (pure)."""
    parts = [p for p in path.split("/") if p]
    if not parts:
        return "home"
    if "products" in parts[:-1]:
        return "product"
    listing = parts[0] == "search" or (parts[0] == "collections" and len(parts) > 1)
    return "list" if listing else "other"


def set_beside(pages: list[dict[str, Any]]) -> None:
    """Set each page's `kind` and `beside`: per device and figure of RANKED_BY, the other pages
    like it together ({went, of, rate, clear}), None for a page with nothing to be set beside
    (under MIN_VISITS in its own base, or fewer than MIN_OTHERS other pages with that base). A
    problem nobody had on either side is not a test, so it does not weaken the correction."""
    for p in pages:
        p["kind"] = page_kind(p["path"])
        p["beside"] = {d: dict.fromkeys(RANKED_BY) for d in DEVICES}
    for d in DEVICES:
        tests: list[tuple[dict[str, Any], dict[str, Any], float, float]] = []
        for k in RANKED_BY:
            judged = [p for p in pages if p["devices"][d]["problems"][k]["of"] >= MIN_VISITS]
            for p in judged:
                if k == "quick_backs" and p["kind"] not in PAGE_KINDS:
                    continue
                others = [
                    o["devices"][d]["problems"][k]
                    for o in judged
                    if o is not p and (k != "quick_backs" or o["kind"] == p["kind"])
                ]
                if len(others) < MIN_OTHERS:
                    continue
                went, of = sum(o["went"] for o in others), sum(o["of"] for o in others)
                a = p["devices"][d]["problems"][k]
                near = {"went": went, "of": of, "rate": round(went / of, 4), "clear": False}
                p["beside"][d][k] = near
                if a["went"] or went:
                    normal = max(went / of, median(o["went"] / o["of"] for o in others))
                    gap = a["went"] / a["of"] - normal
                    tests.append((a, near, gap, chance(a["went"], a["of"], went, of)))
        for (a, near, gap, _), c in zip(tests, corrected([t[3] for t in tests]), strict=True):
            near["clear"] = c < CHANCE and a["went"] >= MIN_WENT and gap >= MIN_GAP


def stands_out(page: dict[str, Any]) -> bool:
    """Whether the page is clearly worse than the pages like it on any device (pure)."""
    return any(b and b["clear"] for per in page["beside"].values() for b in per.values())


def totals(by: dict[str, dict[str, list[dict[str, Any]]]]) -> dict[str, dict[str, dict[str, int]]]:
    """Per device, how many page visits had each problem, of how many, over every page read. Clarity
    counts sessions per page, so a visitor who saw three pages counts three times (pure)."""
    out: dict[str, dict[str, dict[str, int]]] = {}
    for d in DEVICES:
        shares = dp.clarity_shares([r for page in by.values() for r in page.get(d, [])])
        out[d] = {k: {"went": s.went, "of": s.of} for k, s in shares.items()}
    return out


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
    """The pages, busiest first, each with its figures for all devices together and per device, set
    beside the pages like it (set_beside); pages with fewer than MIN_VISITS visits are only counted
    (`too_few`), but are in `totals` (and `totals_before`) (pure).

    With `before` (the week before), each page also gets its figures that week (`before`) and the
    judged change per device (`change`, see judge); a page busy only the week before stays listed
    (`fewer_now`), after the others, so a page whose visits collapsed does not vanish. `counts`
    holds, per device, the pages that got worse or better, worked out before the list is cut;
    pages that got worse or better, or are clearly worse than the pages like them, are always
    listed."""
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
    set_beside(pages)
    pages.sort(
        key=lambda p: (
            bool(p.get("fewer_now")),
            -p["devices"]["all"]["visits"],
            p["path"],
        )
    )
    shown = [p for n, p in enumerate(pages) if n < SHOWN or changed(p) or stands_out(p)]
    return {
        "pages": shown,
        "more": len(pages) - len(shown),
        "too_few": too_few,
        "counts": counts,
        "totals": totals(now),
        "totals_before": totals(old) if before is not None else None,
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


def min_days(n: int) -> int:
    """The stored days a period of `n` days needs before it is compared: MIN_DAYS of a week's 7,
    and the same share of any other length, rounded up (pure)."""
    return -(-n * MIN_DAYS // DAYS)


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
    `today`, 1,000 at a time. When the read is cut (over READ_PAGES pages, more for more days), its
    oldest day is only partly read (newest first), so that day is dropped whole. A window that
    starts on or after `today` cannot belong to an earlier day, so it is not asked for. Raises
    SupabaseError."""
    first = today - timedelta(days=days)
    params = [
        ("select", SELECT),
        ("store_id", f"eq.{store_id}"),
        ("source", "eq.clarity"),
        ("channel", "eq.all"),
        ("window_end", f"gt.{first.isoformat()}"),
        ("window_start", f"lt.{today.isoformat()}"),
        ("order", ORDER),
    ]
    out: list[dict[str, Any]] = []
    pages = max(READ_PAGES, -(-days * ROWS_A_DAY // 1000))
    for n in range(pages):
        got = c.select(BEHAVIOUR_TABLE, params, offset=n * 1000, limit=1000).rows
        out.extend(as_row(g) for g in got)
        if len(got) < 1000:
            break
    else:
        log.warning(
            "CRO Page attention: %s has over %s stored Clarity rows in %s days; the oldest day "
            "read is left out",
            store_id,
            pages * 1000,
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


def _both(c: SupabaseClient, store_id: str, cur: Days, base: Days | None) -> list[list[Any]]:
    """The stored rows of the days shown and of the days compared with ([] without any), one Clarity
    read a day. Periods that touch are one read, as before; others are read apart, so the days
    between them are never read. Raises SupabaseError."""
    after = timedelta(days=1)

    def read(w: Days) -> list[dict[str, Any]]:
        return one_window_a_day(stored(store_id, w[1] + after, c, (w[1] - w[0]).days + 1))

    if base is None:
        return [read(cur), []]
    if base[1] + after < cur[0]:
        return [read(cur), read(base)]
    rows = read((base[0], cur[1]))
    return [[r for r in rows if w[0] <= stored_day(r) <= w[1]] for w in (cur, base)]


def for_tab(
    brand: str, store: str, today: date, picked: tuple[Days, Days | None] | None = None
) -> dict[str, Any]:
    """The Page attention view: days shown, the pages, the store's web address (for the copied
    page address), the Clarity links and `notes` for the Updates drawer. `picked` holds the days to
    show and the days to compare with (None: no comparison); without it, the last week against the
    week before. Never raises."""
    cur, base = picked or weeks(today)
    length = (cur[1] - cur[0]).days + 1
    need = min_days(length)
    out: dict[str, Any] = {
        "days": length,
        "min_visits": MIN_VISITS,
        "pages": [],
        "more": 0,
        "too_few": 0,
        "from": None,
        "to": None,
        "counts": None,
        "totals": None,
        "totals_before": None,
        "compare": None,
        **link_info(brand),
        "notes": {},
    }
    try:
        c = cro_client()
        if not is_new_db(c):
            out["notes"]["clarity"] = "Page attention needs the new database."
            return out
        rows, before = _both(c, data.store_row(store, c)["id"], cur, base)
    except SupabaseError as e:
        log.warning("CRO Page attention: stored Clarity rows for %s not read: %s", store, e.message)
        out["notes"]["clarity"] = f"Clarity's stored figures could not be read: {e.message[:200]}."
        return out
    if not rows:
        which = f"for {cur[0]} to {cur[1]}" if picked else f"for the last {DAYS} days"
        out["notes"]["clarity"] = (
            f"Clarity has no stored figures {which}. They are read once a day "
            "where the background jobs run (CRO_CLARITY_READ); the reason for a failed read is in "
            "the server log."
        )
        return out
    days = sorted({stored_day(r) for r in rows})
    this_days, old_days = read_days(rows), read_days(before)
    on = base is not None and len(this_days) >= need and len(old_days) >= need
    out.update(rank(rows, before if on else None))
    out.update({"from": days[0].isoformat(), "to": days[-1].isoformat()})
    out["compare"] = {
        "on": on,
        "min_days": need,
        "this": week_info(this_days, *cur),
        "before": week_info(old_days, *base) if base else None,
        "starts": None if on or picked else starts_on(this_days | old_days, today),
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


_picked: Kept[dict[str, Any]] = Kept(PICKED_KEPT)


# Picked dates are read one at a time: two months of rows can take about 60 MB of the 1 GB.
_reading = threading.Lock()


def for_dates(brand: str, store: str, today: date, cur: Days, base: Days | None) -> dict[str, Any]:
    """The view for picked dates: the kept opening view when they are the last week against the week
    before, otherwise for_tab for those days, kept KEEP_SECONDS (an answer with a `clarity` note is
    not kept)."""
    if (cur, base) == weeks(today):
        return kept_for_tab(brand, store, today)

    def load() -> dict[str, Any]:
        with _reading:
            return for_tab(brand, store, today, (cur, base))

    return _picked.get(
        (store, cur, base),
        load,
        lambda out: 0.0 if "clarity" in out["notes"] else KEEP_SECONDS,
    )


def forget_kept() -> None:
    """Drop the kept answers (tests)."""
    _picked.clear()
    with _kept_lock:
        _kept.clear()

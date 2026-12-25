"""CRO Site health, "Why taps are slow on phones" (owner, 16 Dec 2026; see
docs/plans/cro-tap-checks.md): the checklist, and the tab's and Action plan's readers.

On phones Google rated both stores' tap response "needs improvement" (225 and 248 ms against a
200 ms limit, 12 Dec 2026). The facts saved by tap_facts.py are turned into a checklist: each check
is one entry of CHECKS (red, amber, green, or grey "not checked"), problems are grouped by what they
are about (one tool tripping two checks is one item), and each red item is an Action plan card
whose Done is judged on the tap trend, not a conversion check. NEEDED tools are never told
"remove", only "load later". The team makes every fix in Shopify, Meta or Google Tag Manager.

Reads (behind CRO_TAP_CHECKS, no outside call): the stored row, Google's daily visitor figures for
the tap trend, the Action plan's card statuses (shared cache) and CRO > Competitors' stored weekly
figures, each in one read.

Error strategy: nothing here fails loudly. Facts older than LAB_FRESH_DAYS (lab) or HOME_FRESH_DAYS
(homepage) count as missing, so their checks show "not checked", never green, with a note in the
Updates drawer saying why. A read that fails is logged and becomes a note (the tab) or no cards
(the Action plan).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import competitor_speed, data
from .competitor_speed import Together, one_by_one
from .config import (
    STORE_BRAND,
    competitors_on,
    cro_client,
    is_new_db,
    switch_on,
    tap_checks_on,
)
from .tap_facts import BY_NAME, PLATFORM, TABLE, tool_of

log = logging.getLogger(__name__)

LAB_FRESH_DAYS = 3  # lab facts older than this many days are not used (the test runs daily)
HOME_FRESH_DAYS = 10  # homepage facts older than this are not used (the read runs weekly)
HEAVY_MS = (100, 250)  # a tool's phone processor time: amber from, red from
ELEMENTS = (1500, 3000)  # page elements: amber from (Google warns from 1,500), red from
TAP_GOAL_MS = 200  # Google's "good" tap response (INP, 75th percentile)
TREND_DAYS = 56  # the tap trend shows 8 weeks: Google's figure covers 28 days
TAP_JUDGE_DAYS = 28  # a fix is judged this long after Done: the figure then covers only after it
KEY_PREFIX = "tap_check:"  # Action plan card keys; Done on these starts no conversion check


# ----------------------------------------------------------------------------- the checks
@dataclass(frozen=True)
class Check:
    """One line of the checklist: when it is red or amber (`rule`), the fix, where and who.
    `rule` gets the facts and returns its findings, [] when fine, or None when not checked. A
    finding's `names` (the tools, ids or files it found), `ms` and `page` are for the screen, so
    it never has to read them out of the evidence sentence."""

    key: str
    title: str
    fix: str
    where: str
    who: str
    rule: Callable[[dict[str, Any]], list[dict[str, Any]] | None]


def _state(value: float, limits: tuple[int, int]) -> str | None:
    amber, red = limits
    return "red" if value >= red else ("amber" if value >= amber else None)


def is_needed(name: str) -> bool:
    """Whether the business relies on a tool (it is told "load later", never "remove") (pure)."""
    tool = BY_NAME.get(name)
    return bool(tool and tool.needed)


def _droppable(name: str) -> bool:
    return name not in PLATFORM and not is_needed(name)


def _heavy(facts: dict[str, Any], counts: Callable[[str], bool]) -> list[dict[str, Any]] | None:
    """Tools that `counts` takes, at or over HEAVY_MS of phone processor time."""
    lab = facts.get("lab")
    if lab is None:
        return None
    out = []
    for t in lab["tools"]:
        if not counts(t["name"]):
            continue
        state = _state(t["ms"], HEAVY_MS)
        if state:
            evidence = f"{t['name']}: {t['ms']:,} ms of phone processor time on {t['page']}"
            found = {"names": [t["name"]], "ms": t["ms"], "page": t["page"]}
            out.append({"subject": t["name"], "state": state, "evidence": evidence, **found})
    return out


def _all_tools(facts: dict[str, Any]) -> set[str] | None:
    """Tool names seen on the homepage and by the lab test; None without a homepage read. Google's
    lab test gives no cookie consent, so a tool loaded only after consent can be missing from it:
    "only one" is never said from the lab test alone (reviewer, 16 Dec 2026)."""
    lab, home = facts.get("lab"), facts.get("home")
    if home is None:
        return None
    return {t["name"] for t in (lab or {}).get("tools") or []} | set(home.get("tools") or [])


def _group(facts: dict[str, Any], group: str) -> list[str] | None:
    names = _all_tools(facts)
    if names is None:
        return None
    return sorted(n for n in names if BY_NAME.get(n) and BY_NAME[n].group == group)


def _ms(facts: dict[str, Any], name: str) -> int:
    return next(
        (t["ms"] for t in (facts.get("lab") or {}).get("tools") or [] if t["name"] == name), 0
    )


def _two_chats(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    chats = _group(facts, "chat")
    if chats is None:
        return None
    if len(chats) < 2:
        return []
    others = [c for c in chats if c != "Shopify chat"] or chats
    subject = max(others, key=lambda n: _ms(facts, n))
    line = f"Chat tools: {', '.join(chats)}"
    return [{"subject": subject, "state": "red", "evidence": line, "names": chats}]


def _more_than_one(
    found: list[str] | None, subject: str, label: str
) -> list[dict[str, Any]] | None:
    """One red finding when more than one of a kind is found (pure): None when not checked."""
    if found is None:
        return None
    if len(found) < 2:
        return []
    line = f"{label}: {', '.join(found)}"
    return [{"subject": subject, "state": "red", "evidence": line, "names": found}]


def _two_recorders(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    found = _group(facts, "recorder")
    subject = next((n for n in found or [] if n != "Microsoft Clarity"), "Session recorders")
    return _more_than_one(found, subject, "Recorders")


def _two_affiliates(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    return _more_than_one(_group(facts, "affiliate"), "Affiliate apps", "Apps")


def _ids(facts: dict[str, Any], kind: str) -> list[str] | None:
    """Pixel or container ids on the homepage and in the lab test, sorted; None without a
    homepage read (see _all_tools)."""
    lab, home = facts.get("lab"), facts.get("home")
    if home is None:
        return None
    return sorted(set((lab or {}).get(kind) or []) | set(home.get(kind) or []))


def _two_pixels(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    return _more_than_one(_ids(facts, "pixels"), "Meta pixel", "Meta pixel ids on the page")


def _two_gtm(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    return _more_than_one(_ids(facts, "gtm"), "Google tags", "Tag Manager containers")


def _auto_events(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    settings = (facts.get("home") or {}).get("pixel_settings")
    read = {k: v for k, v in (settings or {}).items() if v.get("state") == "read"}
    if not read:
        return None
    on = sorted(k for k, v in read.items() if v.get("automatic_events"))
    if not on:
        return []
    line = f"Automatic events on for pixel {', '.join(on)}"
    return [{"subject": "Meta pixel", "state": "red", "evidence": line, "names": on}]


def _loaded_twice(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    lab, home = facts.get("lab"), facts.get("home")
    if home is None:
        return None
    own = home.get("own_host") or ""
    found = {t["file"]: t for t in (lab or {}).get("twice") or []}
    for t in home.get("twice") or []:
        found.setdefault(t["file"], {**t, "page": "/"})
    out = []
    for f, t in sorted(found.items()):
        subject = tool_of(f"https://{f}", own)
        name = f.rsplit("/", 1)[-1] or subject  # an address ending in "/" has no file name
        line = f"{name} runs {t['times']} times on {t['page']}"
        out.append({"subject": subject, "state": "red", "evidence": line, "names": [name]})
    return out


def _elements_check(facts: dict[str, Any]) -> list[dict[str, Any]] | None:
    lab = facts.get("lab")
    if lab is None or lab.get("elements") is None:
        return None
    big = lab["elements"]
    state = _state(big["count"], ELEMENTS)
    if not state:
        return []
    line = f"{big['count']:,} page elements on {big['page']}"
    return [{"subject": "Page size", "state": state, "evidence": line}]


CHECKS: tuple[Check, ...] = (
    Check(
        "heavy_drop",
        "Heavy tool we can drop",
        "Remove it, or let one tool do the job.",
        "Shopify > Apps",
        "Developer",
        lambda f: _heavy(f, _droppable),
    ),
    Check(
        "heavy_needed",
        "Heavy tool we need",
        "Keep it; load it later (after the first tap or scroll) or only on the pages that need it.",
        "App settings or the theme developer",
        "Developer",
        lambda f: _heavy(f, is_needed),
    ),
    Check(
        "two_chats",
        "Two chat tools",
        "Keep one chat.",
        "Shopify > Apps, or Shopify Inbox settings",
        "Other (customer service)",
        _two_chats,
    ),
    Check(
        "auto_events",
        "Meta automatic events",
        "The Ads team first confirms no custom conversion uses automatic button events, then "
        'switches "Automatic events" off.',
        "Meta Events Manager > the pixel > Settings",
        "Other (Ads team)",
        _auto_events,
    ),
    Check(
        "two_pixels",
        "Two Meta pixels",
        "The Ads team confirms which pixel the ad sets use; remove the other.",
        "Theme code, or Shopify > Facebook & Instagram",
        "Other (Ads team)",
        _two_pixels,
    ),
    Check(
        "two_gtm",
        "Two Google Tag Manager containers",
        "Keep one, after checking which one Google Ads conversions use.",
        "Google Tag Manager, or the theme code",
        "Other (Ads team)",
        _two_gtm,
    ),
    Check(
        "loaded_twice",
        "Script loaded twice",
        "Remove the second copy (often an app embed plus a pasted snippet).",
        "Shopify > Online Store > Customize > App embeds",
        "Developer",
        _loaded_twice,
    ),
    Check(
        "two_recorders",
        "Two session recorders",
        "Keep Microsoft Clarity (Flowmerce CRO reads it) and remove the other.",
        "Shopify > Apps",
        "Developer",
        _two_recorders,
    ),
    Check(
        "two_affiliates",
        "Two affiliate apps",
        "Keep one.",
        "Shopify > Apps",
        "Other",
        _two_affiliates,
    ),
    Check(
        "elements",
        "Too many page elements",
        "Show fewer products per page and simpler menus.",
        "Theme developer",
        "Developer",
        _elements_check,
    ),
)
RANK = {"red": 0, "amber": 1}


def fresh_facts(row: dict[str, Any] | None, today: date) -> dict[str, Any]:
    """The row's lab and homepage facts that are recent enough to use (pure); an old or missing
    part is None, so its checks show "not checked"."""
    row = row or {}
    return {
        "lab": _if_fresh(row.get("lab"), row.get("lab_day"), today, LAB_FRESH_DAYS),
        "home": _if_fresh(row.get("home"), row.get("home_day"), today, HOME_FRESH_DAYS),
        "lab_day": row.get("lab_day"),
        "home_day": row.get("home_day"),
    }


def _if_fresh(part: Any, day: Any, today: date, days: int) -> dict[str, Any] | None:
    if not part or not day:
        return None
    return part if date.fromisoformat(str(day)[:10]) >= today - timedelta(days=days) else None


def checklist(facts: dict[str, Any]) -> dict[str, Any]:
    """The checklist (pure): `items` are the problems grouped by what they are about (one tool
    tripping two checks is one item with both reasons), worst first; `passed` and `not_checked`
    list the other checks by title."""
    items: dict[str, dict[str, Any]] = {}
    passed: list[str] = []
    not_checked: list[str] = []
    for check in CHECKS:
        found = check.rule(facts)
        if found is None:
            not_checked.append(check.title)
            continue
        if not found:
            passed.append(check.title)
        for f in found:
            item = items.setdefault(f["subject"], {"subject": f["subject"], "reasons": []})
            reason = {
                "check": check.key,
                "title": check.title,
                "state": f["state"],
                "evidence": f["evidence"],
                "names": f.get("names", []),
                "ms": f.get("ms"),
                "page": f.get("page"),
                "fix": check.fix,
                "where": check.where,
                "who": check.who,
            }
            item["reasons"].append(reason)
    out = []
    for item in items.values():
        state = min((r["state"] for r in item["reasons"]), key=RANK.__getitem__)
        out.append({**item, "state": state, "key": card_key(item["subject"])})
    out.sort(key=lambda i: (RANK[i["state"]], i["subject"]))
    return {"items": out, "passed": passed, "not_checked": not_checked}


def card_key(subject: str) -> str:
    """The Action plan card key of a checklist item (pure), stable from day to day."""
    return KEY_PREFIX + re.sub(r"[^a-z0-9]+", "_", subject.lower()).strip("_")


def is_tap_key(key: str) -> bool:
    """Whether a card or task comes from these checks: Done on it is judged on the tap trend, not
    by a before/after conversion check (pure)."""
    return str(key).startswith(KEY_PREFIX)


def tools_table(facts: dict[str, Any]) -> list[dict[str, Any]]:
    """The "What runs on our pages" rows (pure): heaviest first, with Needed by us marked."""
    return [
        {**t, "needed": is_needed(t["name"])} for t in (facts.get("lab") or {}).get("tools") or []
    ]


# ----------------------------------------------------------------------------- reading
def stored_row(store_id: str, c: SupabaseClient) -> dict[str, Any] | None:
    """The store's saved facts, or None. Raises SupabaseError."""
    rows = c.select(
        TABLE,
        [("select", "lab,lab_day,home,home_day"), ("store_id", f"eq.{store_id}")],
        limit=1,
    ).rows
    return rows[0] if rows else None


def tap_trend(store_id: str, today: date, c: SupabaseClient) -> list[dict[str, Any]]:
    """Google's phone tap response (INP, 28-day figure) by day over TREND_DAYS, from the stored
    daily visitor report rows, in one read. Raises SupabaseError."""
    rows = c.select(
        "cro_page_speed",
        [
            ("select", "day,metrics"),
            ("store_id", f"eq.{store_id}"),
            ("source", "eq.field"),
            ("device", "eq.mobile"),
            ("status", "eq.ok"),
            ("day", f"gte.{(today - timedelta(days=TREND_DAYS)).isoformat()}"),
            ("order", "day.asc"),
        ],
        limit=TREND_DAYS + 7,
    ).rows
    return trend_points(rows)


def trend_points(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Day and tap response (ms) from visitor report rows that have one (pure)."""
    out = []
    for r in rows:
        inp = ((r.get("metrics") or {}).get("inp") or {}).get("p75")
        if isinstance(inp, int | float):
            out.append({"day": str(r["day"])[:10], "inp": int(inp)})
    return out


def done_marks(
    statuses: dict[str, dict[str, Any]], titles: dict[str, str], tz: tzinfo
) -> list[dict[str, Any]]:
    """The Done days of these cards in the store's time zone, newest first (pure): `statuses` as
    data.rec_statuses gives them, `titles` the subject per key (a key no longer listed shows its
    key)."""
    out = []
    for key, s in statuses.items():
        if not is_tap_key(key) or s.get("status") != "done":
            continue
        when = store_day(s.get("updated_at") or s.get("status_at"), tz)
        if when:
            out.append(
                {"key": key, "day": when, "subject": titles.get(key, key[len(KEY_PREFIX) :])}
            )
    return sorted(out, key=lambda m: m["day"], reverse=True)


def store_day(moment: Any, tz: tzinfo) -> str | None:
    """A stored moment as the store's YYYY-MM-DD (pure): a UTC time becomes the store's day; a
    plain date stays; anything unreadable is None."""
    text = str(moment or "")
    if not text:
        return None
    try:
        when = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if len(text) <= 10:
        return when.date().isoformat()
    return (when if when.tzinfo else when.replace(tzinfo=UTC)).astimezone(tz).date().isoformat()


def faster_competitors(figures: list[float | None], ours_ms: int | None) -> dict[str, int]:
    """How many competitors have a phone tap figure, and how many of them beat ours (pure)."""
    known = [v for v in figures if isinstance(v, int | float)]
    faster = sum(1 for v in known if ours_ms is not None and v < ours_ms)
    return {"with_figure": len(known), "faster": faster}


# ----------------------------------------------------------------------------- the tab and the plan
def for_tab(store: str, local_now: datetime, together: Together = one_by_one) -> dict[str, Any]:
    """Site health's "Why taps are slow on phones" from the stored rows (no outside call): `tap`
    (answer, tools, checklist, tap trend, Done days) and `tap_notes` for the Updates drawer.
    `local_now` is now in the store's time zone; `together` runs the independent reads at the same
    time (the page's own runner: one after another, three reads took 0.9 s from this computer, 16
    Dec 2026). Nothing while CRO_TAP_CHECKS is off. Never raises: a failed read is a note."""
    if not tap_checks_on():
        return {}
    today = local_now.date()
    brand = STORE_BRAND.get(store, store.lower())
    try:
        c = cro_client()
        if not is_new_db(c):
            return {"tap_notes": {"tap": "The tap checks need the new database."}}
        store_id = str(data.store_row(store, c)["id"])
        row, trend, statuses, rivals = together(
            lambda: stored_row(store_id, c),
            lambda: tap_trend(store_id, today, c),
            lambda: _statuses(store),
            lambda: _rival_figures(brand, local_now, together),
        )
    except SupabaseError as e:
        log.warning("CRO tap checks for %s not read: %s", store, e.message)
        return {"tap_notes": {"tap": _read_failed(e)}}
    facts = fresh_facts(row, today)
    found = checklist(facts)
    titles = {i["key"]: i["subject"] for i in found["items"]}
    ours = trend[-1]["inp"] if trend else None
    tap = {
        **found,
        "inp": ours,
        "inp_day": trend[-1]["day"] if trend else None,
        "goal": TAP_GOAL_MS,
        "competitors": faster_competitors(rivals, ours),
        "tools": tools_table(facts),
        "pages": (facts["lab"] or {}).get("pages") or [],
        "lab_day": facts["lab_day"],
        "home_day": facts["home_day"],
        "trend": trend,
        "done": done_marks(statuses, titles, local_now.tzinfo or UTC),
    }
    return {"tap": tap, "tap_notes": missing_notes(facts)}


def plan_items(store: str, today: date) -> list[dict[str, Any]]:
    """The red checklist items for the Action plan's cards, from the stored row in one read; []
    while switched off or when the row cannot be read (logged)."""
    if not tap_checks_on():
        return []
    try:
        c = cro_client()
        if not is_new_db(c):
            return []
        row = stored_row(str(data.store_row(store, c)["id"]), c)
    except SupabaseError as e:
        log.warning("CRO tap checks for the Action plan of %s not read: %s", store, e.message)
        return []
    items = checklist(fresh_facts(row, today))["items"]
    return [i for i in items if i["state"] == "red"]


def missing_notes(facts: dict[str, Any]) -> dict[str, str]:
    """Why part of the checklist shows "not checked", for the Updates drawer (pure but for the
    switches it names)."""
    notes: dict[str, str] = {}
    if facts["lab"] is None:
        notes["tap_lab"] = (
            "Tap checks: Google's daily lab test is off (CRO_LAB_TEST_READ), so tool times and "
            "page size are not checked."
            if not switch_on("CRO_LAB_TEST_READ")
            else f"Tap checks: no lab test from the last {LAB_FRESH_DAYS} days is saved yet; the "
            "test runs once a day."
        )
    if facts["home"] is None:
        notes["tap_home"] = (
            "Tap checks: the weekly homepage read is off (CRO_HOMEPAGE_READ), so pixel, tag and "
            "app checks are not checked."
            if not switch_on("CRO_HOMEPAGE_READ")
            else f"Tap checks: no homepage read from the last {HOME_FRESH_DAYS} days is saved "
            "yet; it runs once a week."
        )
    return notes


def _read_failed(e: SupabaseError) -> str:
    if e.state == "schema_missing":
        return "The tap checks cannot be shown yet: run new-database-sql/cro_site_check.sql."
    return f"The tap checks could not be read: {e.message[:200]}."


def _statuses(store: str) -> dict[str, dict[str, Any]]:
    """The Action plan's card statuses (shared short cache), or {} when they cannot be read."""
    try:
        return data.recent(("rec_status", store), lambda: data.rec_statuses(store))
    except SupabaseError as e:
        log.warning("CRO tap checks: card statuses of %s not read: %s", store, e.message)
        return {}


def _rival_figures(brand: str, now: datetime, together: Together) -> list[float | None]:
    """The tracked competitors' newest phone tap figures (CRO > Competitors' stored weekly
    figures); none while Competitors is off or cannot be read (logged)."""
    if not competitors_on():
        return []
    try:
        rivals = competitor_speed.kept_figures(brand, now, together)
        return [r["phone"]["inp"] for r in rivals]
    except SupabaseError as e:
        log.warning("CRO tap checks: competitor speed for %s not read: %s", brand, e.message)
        return []

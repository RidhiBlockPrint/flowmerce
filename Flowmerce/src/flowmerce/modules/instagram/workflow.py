"""The Instagram work-step rules (owner, 17 Dec 2026; docs/plans/instagram-calendar.md, 2.1).

Pure: no database, no clock. The current moment and the time zones are passed in, so tests pin them.

Every post has six steps, Idea → Script → Shoot → Editing → Verification → Post. Work-step due dates
are counted back from the post date with the team's lead times for the post's format; a work step
that lands on a day off moves to the working day before; the Post step always stays on the post
date. The team may skip any step: these rules remind, they never block.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any, Final
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

STEPS: Final = ("idea", "script", "shoot", "editing", "verification", "post")
WORK_STEPS: Final = STEPS[:-1]
POST_STEP: Final = "post"
STEP_LABELS: Final = {
    "idea": "Idea",
    "script": "Script",
    "shoot": "Shoot",
    "editing": "Editing",
    "verification": "Verification",
    "post": "Post",
}
STATES: Final = ("todo", "done", "skipped")
TODO, DONE, SKIPPED = STATES
SEND_BACK_TO: Final = ("script", "editing")
STORY: Final = "story"  # the starting Story format: not a feed post (month counts)
# Steps a new post of a format starts Skipped, while INSTAGRAM_STAGE_PANEL is on (owner, 18 Dec
# 2026; decision 4 of docs/plans/instagram-post-panel.md): a Story has no script, voiceover or
# caption to write. The team can set the step back to To do; posts already stored are not changed.
SKIPPED_AT_START: Final[dict[str, tuple[str, ...]]] = {"story": ("script",)}


def starting_state(fmt: str, step: str) -> str:
    """The state a new post's step starts in under the calmer panel's rule."""
    return SKIPPED if step in SKIPPED_AT_START.get(fmt, ()) else TODO


# Days before the post date each step is due (plan, section 2.1; the team changes them in Lists).
STARTING_LEAD_TIMES: Final[dict[str, dict[str, int]]] = {
    "reel": {"idea": 14, "script": 10, "shoot": 7, "editing": 4, "verification": 2, "post": 0},
    "carousel": {"idea": 10, "script": 7, "shoot": 5, "editing": 3, "verification": 2, "post": 0},
    "image": {"idea": 7, "script": 5, "shoot": 4, "editing": 2, "verification": 1, "post": 0},
    "story": {"idea": 3, "script": 2, "shoot": 2, "editing": 1, "verification": 1, "post": 0},
}
# A format the team added without its own lead times uses the Reel's (the longest, so never late).
FALLBACK_FORMAT: Final = "reel"
MAX_LEAD_DAYS: Final = 90
# ISO weekdays (Monday 1 … Sunday 7). Owner's decision 4: Sunday only.
STARTING_DAYS_OFF: Final = (7,)

# The starting lists (owner's decisions 1 and 2): key, label, colour. The team edits them in Lists.
STARTING_LISTS: Final[dict[str, list[tuple[str, str, str]]]] = {
    "purpose": [
        ("educational", "Educational", "#2f6fb0"),
        ("informational", "Informational", "#5a8f7b"),
        ("product", "Product", "#b5652b"),
        ("conversion", "Conversion", "#b23a48"),
        ("inspirational", "Inspirational", "#8a5fb0"),
        ("community", "Community", "#c29a2b"),
    ],
    "pillar": [
        ("craft", "Craft and process", "#7a5c3e"),
        ("styling", "Styling", "#4f7a8a"),
        ("product_offer", "Product and offer", "#b5652b"),
        ("education_care", "Education and care", "#2f6fb0"),
        ("customers", "Customers and creators", "#c29a2b"),
    ],
    "format": [
        ("reel", "Reel", "#b23a48"),
        ("carousel", "Carousel", "#2f6fb0"),
        ("image", "Single image", "#5a8f7b"),
        ("story", "Story", "#8a5fb0"),
    ],
}
# Where the team films (owner, 22 Dec 2026; section 3.4 of
# docs/plans/instagram-content-planner-fixes.md): a list like the others, there only while the
# content engine is on (service._starting_lists).
STARTING_PLACES: Final[dict[str, list[tuple[str, str, str]]]] = {
    "place": [
        ("dining_table", "Dining table", "#b5652b"),
        ("kitchen", "Kitchen", "#c29a2b"),
        ("living_room", "Living room", "#5a8f7b"),
        ("bedroom", "Bedroom", "#8a5fb0"),
        ("outdoors", "Outdoors", "#4f7a8a"),
        ("workshop", "Workshop", "#7a5c3e"),
    ],
}

# Organic first (owner, 17 Dec 2026): AI-made media at most 5-10% of a brand's posts in a month.
AI_AMBER_SHARE: Final = 0.05
AI_RED_SHARE: Final = 0.10
TODAY_HORIZON_DAYS: Final = 7
# How far ahead "at risk" looks for a post date that leaves every open step its lead time.
MAX_MOVE_DAYS: Final = 120


def store_moment(publish_at: datetime, store_timezone: str) -> datetime:
    """The post's moment on its store's own clock: its date is the day the calendar shows it on."""
    return publish_at.astimezone(ZoneInfo(store_timezone))


def team_today(now: datetime, team_timezone: str) -> date:
    """Today's date where the team works (India): it decides what is due today and what is late."""
    return now.astimezone(ZoneInfo(team_timezone)).date()


def lead_times_for(fmt: str, lead_times: Mapping[str, Mapping[str, int]]) -> dict[str, int]:
    """The lead times of one format: the team's own, else the starting ones, else the Reel's."""
    own = lead_times.get(fmt)
    if own is not None and not isinstance(own, Mapping):
        log.warning("Instagram: stored lead times for %s are %r, not days per step.", fmt, own)
        own = None
    own = own or STARTING_LEAD_TIMES.get(fmt)
    base = STARTING_LEAD_TIMES[FALLBACK_FORMAT]
    return {s: _clamp((own or {}).get(s, base[s])) for s in STEPS} | {POST_STEP: 0}


def due_dates(day: date, lead: Mapping[str, int], days_off: Iterable[int]) -> dict[str, date]:
    """Each step's automatic due date for a post on `day`: work steps counted back and moved off
    days off; the Post step on the post date itself."""
    off = frozenset(days_off)
    out = {s: working_day_before(day - timedelta(days=lead.get(s, 0)), off) for s in WORK_STEPS}
    out[POST_STEP] = day
    return out


def working_due_dates(
    day: date, lead: Mapping[str, int], days_off: Iterable[int]
) -> dict[str, date]:
    """As due_dates, but a lead time counts only the days the team works (owner, 29 Dec 2026: a
    Reel is made in 3 days, a carousel in 2): a Reel posted on a Monday with its Shoot 1 day before
    is filmed on Saturday, not on the Sunday off. The work for a post on a day off ends on the
    working day before, and every step keeps its distance from that day."""
    off = frozenset(days_off)
    last = working_day_before(day, off)
    out = {s: working_days_before(last, lead.get(s, 0), off) for s in WORK_STEPS}
    out[POST_STEP] = day
    return out


def working_days_before(day: date, count: int, days_off: frozenset[int]) -> date:
    """The working day `count` working days before `day`; `day` itself for 0. With every weekday
    off, plain days."""
    for _ in range(max(0, count)):
        day = working_day_before(day - timedelta(days=1), days_off)
    return day


def working_day_before(day: date, days_off: frozenset[int]) -> date:
    """`day`, or the nearest earlier day that is not a day off. With every weekday off, `day`."""
    if len(days_off & set(range(1, 8))) >= 7:
        return day
    while day.isoweekday() in days_off:
        day -= timedelta(days=1)
    return day


def next_working_day(day: date, days_off: Iterable[int]) -> date:
    """The first day after `day` that is not a day off. With every weekday off, the day after."""
    off = frozenset(days_off)
    following = day + timedelta(days=1)
    if len(off & set(range(1, 8))) >= 7:
        return following
    while following.isoweekday() in off:
        following += timedelta(days=1)
    return following


def redate(
    steps: Iterable[Mapping[str, Any]], automatic: Mapping[str, date]
) -> list[dict[str, Any]]:
    """The steps after the post moved: open steps not set by hand take their new automatic date;
    done, skipped and hand-set steps keep theirs."""
    out = []
    for s in steps:
        row = dict(s)
        if row.get("state", TODO) == TODO and not row.get("due_by_hand"):
            row["due_on"] = automatic[row["step"]]
        out.append(row)
    return out


def closed(
    steps: Iterable[Mapping[str, Any]], which: Collection[str], today: date
) -> list[dict[str, Any]]:
    """The steps of `which` that are still To do, marked Done today; Skipped and Done ones are left
    out."""
    return [
        {**s, "state": DONE, "done_on": today.isoformat()}
        for s in steps
        if s["step"] in which and s.get("state", TODO) == TODO
    ]


def send_back(
    steps: Iterable[Mapping[str, Any]], to_step: str, earliest: date
) -> list[dict[str, Any]]:
    """Verification sends a post back: `to_step` and the later work steps that were Done open again,
    due on `earliest` at the soonest (the team's next working day, from next_working_day). Skipped
    steps stay skipped; the Post step is not touched."""
    if to_step not in SEND_BACK_TO:
        raise ValueError(f"A post can be sent back to {' or '.join(SEND_BACK_TO)} only.")
    reopen = set(WORK_STEPS[WORK_STEPS.index(to_step) :])
    out = []
    for s in steps:
        row = dict(s)
        if row["step"] in reopen and (row["step"] == to_step or row.get("state") == DONE):
            row["state"], row["done_on"] = TODO, None
            row["due_on"] = max(_as_date(row["due_on"]), earliest)
        out.append(row)
    return out


def flag(step: Mapping[str, Any], today: date) -> str:
    """'late' for an open step past its date, 'soon' for one due today or tomorrow, else ''.
    Done and skipped steps are never late."""
    if step.get("state", TODO) != TODO:
        return ""
    due = _as_date(step["due_on"])
    if due < today:
        return "late"
    return "soon" if due <= today + timedelta(days=1) else ""


def at_risk(steps: Iterable[Mapping[str, Any]], today: date) -> bool:
    """A post is at risk while any of its work steps is late."""
    return any(s["step"] in WORK_STEPS and flag(s, today) == "late" for s in steps)


def earliest_safe_day(
    steps: Iterable[Mapping[str, Any]],
    today: date,
    due_on_day: Callable[[date], Mapping[str, date]],
) -> date | None:
    """For a post at risk: the first post date from today on that gives every open work step dated
    automatically a due date of today or later (`due_on_day` gives a post date's due dates). Steps
    dated by hand keep their date when the post moves, so they are left out. None when no open step
    is dated automatically, or no date within MAX_MOVE_DAYS fits."""
    auto = [
        s["step"]
        for s in steps
        if s["step"] in WORK_STEPS and s.get("state", TODO) == TODO and not s.get("due_by_hand")
    ]
    if not auto:
        return None
    for offset in range(MAX_MOVE_DAYS + 1):
        day = today + timedelta(days=offset)
        due = due_on_day(day)
        if all(due[s] >= today for s in auto):
            return day
    return None


def today_groups(
    items: Iterable[Mapping[str, Any]], today: date
) -> dict[str, list[dict[str, Any]]]:
    """Open steps sorted into Late, Today and This week (the next TODAY_HORIZON_DAYS days), each
    soonest first, then by post date. Skipped and done steps are left out."""
    groups: dict[str, list[dict[str, Any]]] = {"late": [], "today": [], "week": []}
    last = today + timedelta(days=TODAY_HORIZON_DAYS)
    for it in items:
        if it.get("state", TODO) != TODO:
            continue
        due = _as_date(it["due_on"])
        key = "late" if due < today else "today" if due == today else "week" if due <= last else ""
        if key:
            groups[key].append(dict(it))
    for rows in groups.values():
        rows.sort(
            key=lambda r: (
                str(r["due_on"]),
                str(r.get("publish_day") or ""),
                STEPS.index(r["step"]),
            )
        )
    return groups


def ai_share(posts: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The share of a month's posts (archived left out) that use AI-made media, and its colour:
    '' up to 5%, 'amber' above 5%, 'red' above 10%. No posts = 0 and no colour."""
    live = [p for p in posts if not p.get("archived")]
    ai = sum(1 for p in live if p.get("ai_media"))
    share = ai / len(live) if live else 0.0
    level = "red" if share > AI_RED_SHARE else "amber" if share > AI_AMBER_SHARE else ""
    return {"posts": len(live), "ai_posts": ai, "share": round(share, 4), "level": level}


def purpose_mix(posts: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """How many of the posts (archived left out) have each purpose."""
    return dict(Counter(str(p.get("purpose") or "") for p in posts if not p.get("archived")))


def month_counts(posts: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The month's counts the calendar sheets keep (owner, 18 Dec 2026; sheet-gaps plan): posts per
    format, feed posts (every format but Stories) and Story days (days with at least one Story, per
    brand, so All adds both brands' days). Archived posts are left out, as in the purpose mix."""
    live = [p for p in posts if not p.get("archived")]
    formats = Counter(str(p.get("format") or "") for p in live)
    story_days = {
        (p.get("store_id"), p.get("publish_day")) for p in live if p.get("format") == STORY
    }
    return {
        "formats": dict(formats),
        "feed": sum(n for f, n in formats.items() if f != STORY),
        "story_days": len(story_days),
    }


def _clamp(days: Any) -> int:
    try:
        return max(0, min(MAX_LEAD_DAYS, int(days)))
    except TypeError, ValueError:
        # Saves check lead times, so only a hand-edited table row gets here: 0 days keeps the post's
        # steps on the calendar instead of failing the page.
        log.warning("Instagram: stored lead time %r is not a number of days; 0 days used.", days)
        return 0


def _as_date(value: Any) -> date:
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])

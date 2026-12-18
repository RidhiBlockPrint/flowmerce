"""Creators and gift rounds from the team's outreach sheets (owner, 18 Dec 2026: "here is each and
every detail we have in our Instagram outreach program for both brands"; plan:
docs/plans/instagram-creator-suggestions.md, 4a).

Pure: the sheets' rows go in already read, creator and gift-round records come out; no database,
no clock (today is passed in). Only the columns named in SHEETS are read, so the sheets' phone
numbers, emails, home addresses and order ids (which hold recipients' names) never leave them.

The rules, in plain words:
- A creator is one Instagram handle, taken from the row's profile link. A row without a usable
  link is counted as skipped, never guessed from a name.
- A creator's numbers (followers, likes and comments on a typical post) come from their latest
  outreach row, as the team typed them; the decision follows the sheet's status. A creator the
  team worked with or is working with is "conditional", the most the app allows while their four
  gates are not marked; no re-check date is set, so 600 past creators never fill Today at once.
- A creator in a gift sheet without a status column (the pillow covers) who was sent a gift worked
  with us; on the other sheets the status decides, as before.
- A gift round is one creator, one brand and one ship date (several products sent the same day are
  one round). Rounds the sheet marks done, or with a link to the creator's post or Reel, are
  Posted; the sheets give no post date for Ridhi or the pillow covers, so Posted carries the gift
  date and the round's notes say so. Any other text in the content-link column is not copied. A
  round still waiting for content stays open only while its content is not yet overdue past both
  reminders (the team's own timings); every other round is closed on the import day (its notes
  say so), so old rounds never fill Today with reminders.
- The pillow-cover sheet's dates were typed day first (15-12-2026); Excel read the ones it could
  as month first, so 01-12-2026 (1 December) is stored as 12 January. That sheet's dates are read
  day first: a date Excel made is turned back when its day could have been a month.
- Discount codes come only from the codes file the owner confirms (handle, brand, code); a code
  is never matched to a creator by guesswork here.
- Ids are made from the workspace, handle, brand and date, so the same import run twice gives the
  same records and adds nothing the second time. Only what the database does not hold is added:
  a creator the team has (by handle or id) keeps its record as the team keeps it, and a creator
  forgotten at their request is never added back.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Final

from .collab_service import CODE
from .vetting import CONDITIONAL, normal_handle

# Fixed so the ids of a creator or round are the same on every run (any fixed value would do).
ID_NAMESPACE: Final = uuid.UUID("6c1f7a52-2f0e-4b8e-9a35-3f6d0c1e7b21")
IMPORTED_BY: Final = "import: outreach sheets"
HEADER_ROWS: Final = 3  # the field names may sit on any of the first three rows
MAX_ROUND: Final = 99  # ig_collab.round's database check
NOT_PROFILES: Final = frozenset({"p", "reel", "reels", "stories", "explore", "tv", "accounts"})
MONTHS: Final = 12
DAY_FIRST: Final = re.compile(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})")
PROFILE: Final = re.compile(r"instagram\.com/([A-Za-z0-9._]+)", re.IGNORECASE)

# Sheet statuses (lower case) and what they mean for a creator or a round.
DONE: Final = frozenset({"collab done", "collab donne"})
WAITING: Final = frozenset(
    {"product shipped", "products shipped", "video in progress", "collab pending", "accepted", ""}
)
WORKED_WITH: Final = DONE | WAITING - {""} | {"giveaway winner"}
DROP: Final = frozenset({"not interested", "out of usa", "declined"})
# What a gift in a sheet without a status column counts as, for the creator's decision only.
GIFTED: Final = "product shipped"
POST: Final = re.compile(r"https://(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/[A-Za-z0-9_-]+")


@dataclass(frozen=True)
class Sheet:
    """One sheet the import reads: its brand and, per field, the column names it may have."""

    brand: str
    fields: Mapping[str, tuple[str, ...]]
    gifts_only: bool = False  # every row is a gift (a row without a ship date is counted)
    day_first: bool = False  # dates typed day first, some misread by Excel as month first


SHEETS: Final[dict[str, Sheet]] = {
    "INF-Ridhi": Sheet(
        "ridhi",
        {
            "link": ("profile link",),
            "date": ("date",),
            "name": ("name",),
            "followers": ("follower count", "followers"),
            "likes": ("likes",),
            "comments": ("comments",),
            "status": ("status",),
            "country": ("country",),
        },
    ),
    "Orders Data": Sheet(
        "ridhi",
        {
            "link": ("profile link",),
            "name": ("influencer name",),
            "product": ("product",),
            "color": ("color",),
            "ship": ("ship date",),
            "status": ("status",),
            "delivery": ("delivery stat",),
        },
        gifts_only=True,
    ),
    "CPC INFLUENCERS": Sheet(
        "cpc",
        {
            "link": ("instagram",),
            "name": ("influencer name",),
            "date": ("date",),
            "status": ("collaboration status",),
            "product": ("product name",),
            "ship": ("shipping date",),
            "content": ("content recieved date", "content received date"),
        },
    ),
    "active collaboration": Sheet(
        "cpc",
        {
            "link": ("`", "instagram"),
            "name": ("influencer name",),
            "date": ("date",),
            "product": ("product name",),
            "ship": ("shipping date",),
            "content": ("content recieved date", "content received date"),
        },
    ),
    # Owner, 18 Dec 2026 ("Build items 1 to 3"): the CPC pillow-cover gifts of late November and
    # December 2026 (sheet "Copy of Mwc Instagram influence", the longest name Excel allows).
    "Copy of Mwc Instagram influence": Sheet(
        "cpc",
        {
            "link": ("instagram id",),
            "name": ("name",),
            "followers": ("followers",),
            "product": ("product",),
            "ship": ("date shipped",),
            "post_link": ("content link",),
        },
        gifts_only=True,
        day_first=True,
    ),
}


@dataclass
class ImportPlan:
    """What the sheets hold, as records ready to add, and what was left out and why."""

    creators: dict[str, dict[str, Any]] = field(default_factory=dict)  # by handle
    rounds: list[dict[str, Any]] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    codes_not_found: list[str] = field(default_factory=list)  # "handle (brand)" from the codes file


@dataclass(frozen=True)
class Additions:
    """What an import adds: the creators and rounds the database does not have yet; the rounds left
    out because the creator already has MAX_ROUND rounds for that brand; and the creators left out
    because they were forgotten at their request."""

    creators: list[dict[str, Any]]
    rounds: list[dict[str, Any]]
    over_limit: int
    forgotten: int = 0


@dataclass(frozen=True)
class Known:
    """What the database already holds, read before an import: creator ids by handle, creator ids
    stored (a renamed creator keeps its id), creators forgotten at their request, round ids, and
    each creator's rounds per store (new rounds are numbered after them)."""

    creator_ids: Mapping[str, str] = field(default_factory=dict)
    stored_ids: frozenset[str] = frozenset()
    forgotten_ids: frozenset[str] = frozenset()
    round_ids: frozenset[str] = frozenset()
    earlier_rounds: Mapping[tuple[str, str], int] = field(default_factory=dict)


# --------------------------------------------------------------------------------------- the plan
def plan_import(
    sheets: Mapping[str, Sequence[Sequence[Any]]],
    codes: Iterable[Mapping[str, str]],
    *,
    workspace_id: str,
    store_ids: Mapping[str, str],
    today: date,
    open_days: int,
) -> ImportPlan:
    """Creators and rounds from the sheets' rows (each sheet a list of rows, field names first).
    `open_days` is how long after the gift a round still waiting for content stays open."""
    plan = ImportPlan()
    outreach: dict[tuple[str, str], list[dict[str, Any]]] = {}
    gifts: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for name, sheet in SHEETS.items():
        for row in read_sheet(sheet, sheets.get(name, ())):
            handle = handle_from(row.get("link"))
            if not handle:
                _count(plan.skipped, "rows without an Instagram profile link")
                continue
            key = (handle, sheet.brand)
            outreach.setdefault(key, []).append(row)
            if row.get("ship") is not None:
                gifts.setdefault(key, []).append(row)
                if "status" not in sheet.fields:
                    row["gifted_without_status"] = True
            elif sheet.gifts_only:
                _count(plan.skipped, "gift rows without a ship date")
    for (handle, brand), rows in outreach.items():
        _add_creator(plan, handle, brand, rows, workspace_id)
    for (handle, brand), rows in gifts.items():
        plan.rounds += _rounds(handle, brand, rows, plan, workspace_id, store_ids, today, open_days)
    _attach_codes(plan, codes)
    return plan


def open_days_of(timings: Mapping[str, int]) -> int:
    """How long after the gift a round still waiting for content stays open: content due plus both
    gentle reminders (the team's own timings; 28 + 2 x 7 = 42 days at the start)."""
    return timings["content_due_days"] + 2 * timings["reminder_gap_days"]


def rows_to_add(plan: ImportPlan, known: Known) -> Additions:
    """The creators and rounds the database does not hold yet (see Known): a creator the team has
    is left as the team keeps it and its new rounds join it; a forgotten creator and their rounds
    are left out; new rounds are numbered after the creator's earlier ones."""
    gone = known.forgotten_ids
    creators = [
        c
        for h, c in plan.creators.items()
        if h not in known.creator_ids and c["id"] not in known.stored_ids | gone
    ]
    ids = {h: known.creator_ids.get(h, c["id"]) for h, c in plan.creators.items()}
    numbers = dict(known.earlier_rounds)
    rounds: list[dict[str, Any]] = []
    over_limit = 0
    for r in sorted(plan.rounds, key=lambda r: (r["handle"], r["store_id"], r["gift_sent_on"])):
        creator_id = ids[r["handle"]]
        key = (creator_id, r["store_id"])
        if r["id"] in known.round_ids or creator_id in gone:
            continue
        numbers[key] = numbers.get(key, 0) + 1
        if numbers[key] > MAX_ROUND:
            over_limit += 1
            continue
        row = {k: v for k, v in r.items() if k not in ("handle", "brand")}
        rounds.append({**row, "creator_id": creator_id, "round": numbers[key]})
    left_out = sum(1 for c in plan.creators.values() if c["id"] in gone)
    return Additions(creators, rounds, over_limit, left_out)


def summary(plan: ImportPlan, adds: Additions) -> dict[str, Any]:
    """Counts (no creator from the sheets is named): what the sheets hold and what an import would
    add, plus the codes-file lines that matched no round (from the owner's own codes file)."""
    creators, rounds = adds.creators, adds.rounds
    by_brand = {
        b: sum(1 for c in plan.creators.values() if c["brands"] in (b, "both"))
        for b in ("ridhi", "cpc")
    }
    return {
        "creators_in_sheets": len(plan.creators),
        "creators_by_brand": by_brand,
        "creators_to_add": len(creators),
        "creators_already_in_flowmerce": len(plan.creators) - len(creators),
        "decisions": _tally(c["decision"] for c in plan.creators.values()),
        "with_numbers": sum(1 for c in plan.creators.values() if c["followers"] is not None),
        "rounds_in_sheets": len(plan.rounds),
        "rounds_to_add": len(rounds),
        "rounds_open": sum(1 for r in rounds if r["stage"] != "closed"),
        "rounds_posted": sum(1 for r in rounds if "posted" in r["stages"]),
        "rounds_with_code": sum(1 for r in rounds if r["discount_code"]),
        "rounds_over_limit": adds.over_limit,
        "forgotten_creators_left_out": adds.forgotten,
        "skipped": dict(plan.skipped),
        "codes_not_found": list(plan.codes_not_found),
    }


# -------------------------------------------------------------------------------------- the sheets
def read_sheet(sheet: Sheet, rows: Sequence[Sequence[Any]]) -> list[dict[str, Any]]:
    """The sheet's rows as {field: value} for the fields it names only. The field names may sit on
    any of the first HEADER_ROWS rows (Ridhi's outreach sheet has counts on row 1 and names on row
    2); the rows after the last one that names a field are data."""
    columns: dict[str, int] = {}
    last_header = -1
    for i, row in enumerate(rows[:HEADER_ROWS]):
        for col, cell in enumerate(row):
            name = _name(cell)
            for f, aliases in sheet.fields.items():
                if f not in columns and name in aliases:
                    columns[f] = col
                    last_header = i
    if "link" not in columns:
        return []
    out = []
    for row in rows[last_header + 1 :]:
        values = {f: row[col] if col < len(row) else None for f, col in columns.items()}
        if any(v not in (None, "") for v in values.values()):
            out.append(_clean(values, day_first=sheet.day_first))
    return out


def handle_from(link: Any) -> str:
    """The handle in an Instagram profile link (or a bare handle); '' when there is none: a post,
    Reel or story link is not a profile."""
    text = str(link or "").strip()
    found = PROFILE.search(text)
    if found:
        text = found.group(1)
        if text.lower() in NOT_PROFILES:
            return ""
    return normal_handle(text.rstrip("."))


# ------------------------------------------------------------------------------------------ helpers
def _add_creator(
    plan: ImportPlan, handle: str, brand: str, rows: list[dict[str, Any]], workspace_id: str
) -> None:
    latest = max(rows, key=lambda r: r.get("date") or date.min)
    statuses = [str(r.get("status") or "") for r in rows]
    if any(r.get("gifted_without_status") for r in rows):
        statuses.append(GIFTED)
    found = plan.creators.get(handle)
    if found is not None:
        found["brands"] = found["brands"] if found["brands"] == brand else "both"
        if _decision(statuses) == CONDITIONAL:
            found["decision"] = CONDITIONAL
        return
    followers = latest.get("followers")
    likes, comments = latest.get("likes"), latest.get("comments")
    plan.creators[handle] = {
        "id": record_id(workspace_id, handle),
        "workspace_id": workspace_id,
        "handle": handle,
        "display_name": _text(latest.get("name"), 60),
        "region": _text(str(latest.get("country") or "").title(), 60),
        "brands": brand,
        "decision": _decision(statuses),
        "decision_note": _text(f"Outreach sheet status: {latest.get('status') or 'none'}", 500),
        "followers": followers,
        "median_likes": likes if likes is not None and comments is not None else None,
        "median_comments": comments if likes is not None and comments is not None else None,
        "numbers_read_at": latest["date"].isoformat() if latest.get("date") else None,
        "numbers_source": "typed",
        "notes": "Imported from the team's outreach sheet (owner, 18 Dec 2026).",
        "created_by": IMPORTED_BY,
        "updated_by": IMPORTED_BY,
    }


def _rounds(
    handle: str,
    brand: str,
    rows: list[dict[str, Any]],
    plan: ImportPlan,
    workspace_id: str,
    store_ids: Mapping[str, str],
    today: date,
    open_days: int,
) -> list[dict[str, Any]]:
    by_day: dict[date, list[dict[str, Any]]] = {}
    for r in rows:
        by_day.setdefault(r["ship"], []).append(r)
    out = []
    for sent, same_day in sorted(by_day.items()):
        stages, note = _stages(same_day, sent, today, open_days)
        out.append(
            {
                "id": record_id(workspace_id, handle, brand, sent.isoformat()),
                "workspace_id": workspace_id,
                "creator_id": plan.creators[handle]["id"],
                "handle": handle,
                "brand": brand,
                "store_id": store_ids[brand],
                "stage": _stage(stages),
                "stages": stages,
                "gift_sent_on": sent.isoformat(),
                "posted_url": _post_link(same_day),
                "discount_code": None,
                "notes": _text(note, 2000),
                "created_by": IMPORTED_BY,
                "updated_by": IMPORTED_BY,
            }
        )
    return out


def _stages(
    rows: list[dict[str, Any]], sent: date, today: date, open_days: int
) -> tuple[dict[str, Any], str]:
    """The round's dated stages and its notes. Posted: the content date when the sheet has one,
    else the gift date when the sheet says the collab is done (the notes say so)."""
    statuses = sorted({str(r.get("status") or "") for r in rows})
    content = min((r["content"] for r in rows if r.get("content")), default=None)
    done = content is not None or any(s in DONE for s in statuses) or bool(_post_link(rows))
    stages: dict[str, Any] = {"gift_sent": {"on": sent.isoformat()}}
    notes = [f"Imported from the outreach sheet on {today.isoformat()}."]
    if statuses != [""]:
        notes.append(f"Sheet status: {', '.join(s for s in statuses if s) or 'none'}.")
    gifted = sorted({_product(r) for r in rows} - {""})
    if gifted:
        notes.append(f"Gifted: {'; '.join(gifted)}.")
    if any(str(r.get("delivery") or "") == "rto" for r in rows):
        notes.append("Returned to sender (RTO).")
    if done:
        stages["posted"] = {"on": (content or sent).isoformat()}
        if content is None:
            notes.append("The sheet gives no post date: Posted carries the gift date.")
    waiting = not done and all(s in WAITING for s in statuses)
    if not (waiting and sent >= today - timedelta(days=open_days)):
        stages["closed"] = {"on": today.isoformat()}
        notes.append("Closed by the import: no reminders for an old round.")
    return stages, " ".join(notes)


def _stage(stages: Mapping[str, Any]) -> str:
    for name in ("closed", "posted", "gift_sent"):
        if name in stages:
            return name
    return "shortlisted"


def _attach_codes(plan: ImportPlan, codes: Iterable[Mapping[str, str]]) -> None:
    for entry in codes:
        handle = normal_handle(entry.get("handle"))
        brand = str(entry.get("brand") or "").strip().lower()
        code = str(entry.get("code") or "").strip()
        mine = [r for r in plan.rounds if r["handle"] == handle and r["brand"] == brand]
        if not CODE.fullmatch(code) or not mine:
            plan.codes_not_found.append(f"{handle or entry.get('handle')} ({brand or '?'})")
            continue
        for r in mine:
            r["discount_code"] = code


def _decision(statuses: Iterable[str]) -> str:
    seen = set(statuses)
    if seen & WORKED_WITH:
        return CONDITIONAL
    if seen and seen <= DROP | {""} and seen & DROP:
        return "drop"
    return "found"


def _post_link(rows: Iterable[Mapping[str, Any]]) -> str | None:
    """The first link to the creator's post or Reel, without its sharing tail (?utm_source=...)."""
    for r in rows:
        found = POST.search(str(r.get("post_link") or ""))
        if found:
            return found.group(0) + "/"
    return None


def _product(row: Mapping[str, Any]) -> str:
    parts = [str(row.get(f) or "").strip() for f in ("product", "color")]
    return " ".join(p for p in parts if p)[:120]


def _clean(values: dict[str, Any], *, day_first: bool = False) -> dict[str, Any]:
    out = dict(values)
    for f in ("date", "ship", "content"):
        if f in out:
            out[f] = _day_first(out[f]) if day_first else _day(out[f])
    for f in ("followers", "likes", "comments"):
        if f in out:
            out[f] = _count_value(out[f])
    if "status" in out:
        out["status"] = " ".join(str(out["status"] or "").lower().split())
    if "delivery" in out:
        out["delivery"] = str(out["delivery"] or "").strip().lower()
    out["name"] = out.get("name") if isinstance(out.get("name"), str) else None
    return out


def _day(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value or "").strip()[:10])
    except ValueError:
        return None


def _day_first(value: Any) -> date | None:
    """A date typed day first: "15-12-2026" as typed, and a date Excel read month first turned back
    (Excel's 12 January from "01-12-2026" is 1 December). A day after the 12th could not have been
    misread, so it is kept."""
    if isinstance(value, datetime | date):
        day = value.date() if isinstance(value, datetime) else value
        return date(day.year, day.day, day.month) if day.day <= MONTHS else day
    found = DAY_FIRST.fullmatch(str(value or "").strip())
    if not found:
        return None
    d, m, y = (int(x) for x in found.groups())
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _count_value(value: Any) -> int | None:
    """A whole count from the sheet (156000.0, "12,600", "12.6k", "35.2K followers"); None when it
    is not one."""
    text = str(value if value is not None else "").strip().lower().replace(",", "")
    text = text.removesuffix("followers").strip()
    scale = 1000 if text.endswith("k") else 1
    try:
        number = float(text.rstrip("k")) * scale
    except ValueError:
        return None
    return int(round(number)) if number >= 0 else None


def _text(value: Any, limit: int) -> str | None:
    text = " ".join(str(value or "").split())
    return text[:limit] or None


def _name(cell: Any) -> str:
    return " ".join(str(cell or "").lower().split())


def _count(counts: dict[str, int], reason: str) -> None:
    counts[reason] = counts.get(reason, 0) + 1


def _tally(values: Iterable[str]) -> dict[str, int]:
    out: dict[str, int] = {}
    for v in values:
        _count(out, v)
    return out


def record_id(*parts: str) -> str:
    """The same id for the same workspace, handle (and brand and day) on every run."""
    return str(uuid.uuid5(ID_NAMESPACE, ":".join(parts)))

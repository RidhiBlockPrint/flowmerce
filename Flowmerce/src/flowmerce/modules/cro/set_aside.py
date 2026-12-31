"""Action plan cards the team set aside: marked Fixed, or ignored with a reason and a note (owner,
31 Dec 2026: "there should be an option to ignore a recommendation, with notes so the AI learns why;
fixed ones move to history").

An ignored "What to do now" card is ignored for what its title names: "Stop the old code X" ignored
does not hide "Stop the old code Y" later (`with_new_problems`).

Whether a card is open, done or ignored is still the recommendation status (`data.rec_statuses`).
This file keeps what that has no room for: the title (a card may be gone by the time History is
read), the reason, the note, who and when. Claude's actions have no status row, so for them (keys
starting with `claude:`) this is the only record. One row per card in the app's settings table, so
two people setting aside two cards never overwrite each other. No SQL is needed.

"Not now" hides a card for NOT_NOW_DAYS, then it is open again. Claude reads the ignored cards with
their notes, and which of its own actions were fixed, the next time it writes a plan
(`for_claude`, `fixed_for_claude`); who did it is not sent.

What fails: a save that fails is an error to the person. When the notes cannot be read, the cards
still show by their saved status and the reason is in the log.
"""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from datetime import date, timedelta, tzinfo
from typing import Any

from ..seo.db import all_rows, now, run
from . import tap_checks

log = logging.getLogger(__name__)

# The reasons the screen offers (frontend/src/lib/cro.js IGNORE_REASONS holds the same keys).
REASONS = {
    "already_done": "Already done",
    "not_our_brand": "Not right for our brand",
    "not_now": "Not now",
    "wrong_info": "Wrong information",
    "other": "Other",
}
NOT_NOW_DAYS = 30
NOTE_MAX = 500
TITLE_MAX = 300
HISTORY_MAX = 200  # newest rows the History shows
CLAUDE_MAX = 40  # newest ignored cards Claude reads
CLAUDE_PREFIX = "claude:"
# The payment alerts (payment_alert.py): hiding one could cost sales, so they cannot be ignored.
NEVER_IGNORED = ("no_orders", "payments_failed")


def _prefix(store: str) -> str:
    return f"cro_aside:{store}:"


def claude_key(title: str) -> str:
    """The key of one of Claude's actions: from its title, so it is the same on every read."""
    digest = hashlib.sha256(" ".join(title.lower().split()).encode()).hexdigest()
    return CLAUDE_PREFIX + digest[:20]


def problem(key: str, status: str, reason: str, note: str) -> str | None:
    """Why this cannot be saved, in words for the person; None when it can (pure)."""
    if status == "ignored" and key in NEVER_IGNORED:
        return "A payment alert cannot be ignored. It goes away by itself when payments are fine."
    if reason and reason not in REASONS:
        return f"reason must be one of: {', '.join(REASONS)}."
    if reason == "other" and not note:
        return "Write a short note that says why."
    if len(note) > NOTE_MAX:
        return f"Keep the note to {NOTE_MAX} characters or fewer."
    return None


def save(
    store: str, key: str, status: str, *, title: str, reason: str, note: str, by: str, today: date
) -> dict[str, Any]:
    """Keep why and when a card was set aside (`status` done or ignored). Saving again replaces."""
    ignored = status == "ignored"
    row: dict[str, Any] = {
        "key": key,
        "status": status,
        "title": (title or key)[:TITLE_MAX],
        "reason": reason if ignored else "",
        "note": note if ignored else "",
        "by": by[:200],
        "at": now(),
        "back_on": (today + timedelta(days=NOT_NOW_DAYS)).isoformat()
        if ignored and reason == "not_now"
        else None,
    }
    run(
        """INSERT INTO app_settings (key, value_json, updated_at, updated_by)
           VALUES (?, ?, ?, NULL)
           ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,
           updated_at=excluded.updated_at""",
        _prefix(store) + key,
        json.dumps(row, ensure_ascii=False),
        row["at"],
    )
    return row


def forget(store: str, key: str) -> None:
    """The card is open again: its reason and note go away."""
    run("DELETE FROM app_settings WHERE key = ?", _prefix(store) + key)


def rows(store: str) -> list[dict[str, Any]]:
    """Every card set aside for a store, newest first; [] (said in the log) when unreadable."""
    prefix = _prefix(store)
    try:
        found = all_rows(
            "SELECT value_json FROM app_settings WHERE substr(key, 1, ?) = ? "
            "ORDER BY updated_at DESC",
            len(prefix),
            prefix,
        )
    except sqlite3.Error as e:
        log.warning("CRO: the reasons for ignored cards of %s were not read: %s", store, e)
        return []
    out = []
    for r in found:
        try:
            row = json.loads(r["value_json"])
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("key"):
            out.append(row)
    return out


def came_back(row: dict[str, Any], today: date) -> bool:
    """A "Not now" whose days are over (pure)."""
    return bool(row.get("back_on")) and str(row["back_on"]) <= today.isoformat()


def with_returned(
    statuses: dict[str, dict[str, Any]], kept: list[dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    """The statuses with every "Not now" whose days are over open again (pure; a new dict)."""
    out = dict(statuses)
    for row in kept:
        saved = out.get(row["key"])
        if saved and saved.get("status") == "ignored" and came_back(row, today):
            out[row["key"]] = {**saved, "status": "open"}
    return out


def with_new_problems(
    statuses: dict[str, dict[str, Any]], kept: list[dict[str, Any]], cards: list[dict[str, Any]]
) -> dict[str, dict[str, Any]]:
    """The statuses with an ignored card open again when its title now names something else (pure; a
    new dict). The words are compared in any order: the codes in a title change places."""
    titles = {r["key"]: str(r.get("title") or "") for r in kept if r.get("status") == "ignored"}
    out = dict(statuses)
    for c in cards:
        was, saved = titles.get(c["key"]), out.get(c["key"])
        if not was or was == c["key"] or not saved or saved.get("status") != "ignored":
            continue
        if sorted(was.split()) != sorted(str(c["title"])[:TITLE_MAX].split()):
            out[c["key"]] = {**saved, "status": "open"}
    return out


def is_ignored(store: str, key: str, today: date) -> bool:
    """Whether the team ignored this card and it has not come back."""
    return any(
        r["key"] == key and r.get("status") == "ignored" and not came_back(r, today)
        for r in rows(store)
    )


def view(row: dict[str, Any], tz: tzinfo) -> dict[str, Any]:
    """One History line for the screen (pure)."""
    return {
        "key": row["key"],
        "title": row.get("title") or row["key"],
        "status": row.get("status"),
        "reason": REASONS.get(str(row.get("reason") or ""), ""),
        "note": row.get("note") or "",
        "by": row.get("by") or "",
        "on": tap_checks.store_day(row.get("at"), tz),
        "back_on": row.get("back_on"),
    }


def history(
    kept: list[dict[str, Any]],
    statuses: dict[str, dict[str, Any]] | None,
    tz: tzinfo,
    today: date,
) -> list[dict[str, Any]]:
    """The History lines, newest first (pure). A row whose card has since been given another status
    is left out; `statuses` is None when they could not be read (then every row shows)."""

    def holds(row: dict[str, Any]) -> bool:
        if came_back(row, today):
            return False
        if statuses is None or str(row["key"]).startswith(CLAUDE_PREFIX):
            return True
        return bool((statuses.get(row["key"]) or {}).get("status") == row.get("status"))

    return [view(r, tz) for r in kept if holds(r)][:HISTORY_MAX]


def hides(row: dict[str, Any], generated_at: str, today: date) -> bool:
    """Whether a row hides Claude's action with its key (pure): an ignored one stays hidden in
    every plan; a fixed one shows again when a later plan still finds it."""
    if row.get("status") == "ignored":
        return not came_back(row, today)
    return str(row.get("at") or "") >= generated_at


def for_claude(kept: list[dict[str, Any]], today: date) -> list[dict[str, str]]:
    """What the team ignored and why, for Claude's next plan (pure). No names."""
    out = []
    for r in kept:
        if r.get("status") != "ignored" or came_back(r, today):
            continue
        line = {
            "recommendation": str(r.get("title") or ""),
            "reason": REASONS.get(str(r.get("reason") or ""), ""),
            "note": str(r.get("note") or ""),
        }
        out.append({k: v for k, v in line.items() if v})
    return out[:CLAUDE_MAX]


def fixed_for_claude(kept: list[dict[str, Any]], tz: tzinfo) -> list[dict[str, str]]:
    """Claude's own actions the team marked fixed, with the day, for its next plan (pure). The other
    fixed cards already reach Claude with their status."""
    out = [
        {"recommendation": str(r.get("title") or ""), "fixed_on": on}
        for r in kept
        if r.get("status") == "done" and str(r["key"]).startswith(CLAUDE_PREFIX)
        if (on := tap_checks.store_day(r.get("at"), tz))
    ]
    return out[:CLAUDE_MAX]

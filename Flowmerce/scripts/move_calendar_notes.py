"""Move the imported calendar posts' Props, Pinned comment and Story frames out of Notes into their
own boxes (owner, 18 Dec 2026: "Build as recommended"; plan: docs/plans/instagram-calendar-sheet-gaps.md;
rules: modules/instagram/content_calendars.py, notes_moves). Run from the Flowmerce folder, after
new-database-sql/instagram_post_extras.sql:

    .venv\\Scripts\\python.exe scripts\\move_calendar_notes.py
        rehearsal: reads the calendars and the posts, prints what would move and what stays, writes
        nothing
    ... --write
        the move, only after the owner has seen the rehearsal and said yes
    ... --undo data\\undo\\calendar-notes-moved-<date>.json [--write]
        the way back: rehearsal first, then --write puts Notes back and empties the boxes it filled,
        only on posts nobody changed since (the others are listed, to put back by hand)

* Only posts the import made are read (created_by 'import: content calendars'). The calendars are
  read from the import's first day, 18 Dec 2026, whatever day this runs, so every post is matched.
* A line the team rewrote in Notes, a box already filled, and frames the files do not match stay in
  Notes and are listed with the reason. Run twice, the second run moves nothing.
* Each post is saved like the screens save it (service.update_post): version-checked, so a post
  someone changed meanwhile is refused and listed, not overwritten; one history line per post.
* Each post saved is added at once to a backup in data/undo/ (the file named in the output): its
  Notes before, the boxes filled and the version its save left. A post refused is not in it, so
  --undo never touches a post the move did not change.
* Errors: a calendar or database that cannot be read stops the run with the reason; a post refused
  while writing (changed meanwhile, or words its box cannot hold) is listed and the rest go on.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from import_content_calendars import read_calendars  # noqa: E402

from flowmerce.modules.instagram import content_calendars as cc  # noqa: E402
from flowmerce.modules.instagram import data, service  # noqa: E402
from flowmerce.modules.shipping.supabase import SupabaseError  # noqa: E402

UNDO_FOLDER = ROOT / "data" / "undo"
# Saves one post's change; answers the version it left, or None when the post refused it.
Save = Callable[[str, dict[str, Any]], int | None]


def main() -> int:
    args = _arguments()
    if args.undo:
        return _undo(args.undo, args.write)
    stored = data.posts_made_by(cc.BY)
    moves = cc.notes_moves(calendar_posts(read_calendars), stored)
    print(json.dumps(_summary(moves, stored), indent=2))
    moving = [m for m in moves if m.moved]
    if not args.write:
        print("Rehearsal only: nothing was written. Add --write after the owner's yes.")
        return 0
    if not moving:
        print("Nothing to move.")
        return 0
    UNDO_FOLDER.mkdir(parents=True, exist_ok=True)
    backup = UNDO_FOLDER / f"calendar-notes-moved-{datetime.now(UTC):%Y-%m-%d-%H%M%S}.json"
    refused = move(moving, {str(r["id"]): r for r in stored}, _save, backup)
    way_back = f" Way back: --undo {backup}" if backup.exists() else ""
    print(f"Moved {len(moving) - len(refused)} posts.{way_back}")
    for title in refused:
        print(f"Refused (changed meanwhile or too long; see above, run again to retry): {title}")
    return 1 if refused else 0


def calendar_posts(read: Callable[[date], list[cc.CalendarPost]]) -> list[cc.CalendarPost]:
    """The calendars from the import's first day, whatever day this runs: every imported post,
    past ones too, is matched to its frames."""
    return read(cc.IMPORT_FIRST_DAY)


def move(
    moving: list[cc.NotesMove], rows: dict[str, dict[str, Any]], save: Save, backup: Path
) -> list[str]:
    """Save each post's move; each one saved is added to the backup at once, with the version its
    save left, so the backup lists only posts this run changed. Answers the titles refused."""
    entries: list[dict[str, Any]] = []
    refused: list[str] = []
    for m in moving:
        version = save(m.post_id, {**m.change, "version": m.version})
        if version is None:
            refused.append(m.title)
            continue
        entries.append(
            {
                "post_id": m.post_id,
                "title": m.title,
                "notes": rows[m.post_id]["notes"],
                "fields": [f for f in m.change if f != "notes"],
                "version": version,
            }
        )
        backup.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
    return refused


def _summary(moves: list[cc.NotesMove], stored: list[dict[str, Any]]) -> dict[str, Any]:
    brand = {data.store(b)["id"]: b for b in ("ridhi", "cpc")}
    store_of = {str(r["id"]): brand.get(r["store_id"], "?") for r in stored}
    moved = Counter(f"{store_of[m.post_id]} {label}" for m in moves for label in m.moved)
    return {
        "imported_posts_read": len(stored),
        "posts_moving": sum(1 for m in moves if m.moved),
        "lines_moving": dict(sorted(moved.items())),
        "stories_with_a_pinned_comment": [
            m.title for m in moves if m.format == "story" and "Pinned comment" in m.moved
        ],
        "left_in_notes": [
            {"post": m.title, "line": lab, "why": why} for m in moves for lab, why in m.kept
        ],
    }


def _save(post_id: str, body: dict[str, Any]) -> int | None:
    """One post saved as the screens save it; None when someone changed it meanwhile or its words
    do not fit (the reason is printed)."""
    try:
        answer = service.update_post(post_id, body, cc.BY, datetime.now(UTC))
    except service.InputError as e:
        print(f"Refused: {e}")
        return None
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return None
    return int(answer["post"]["version"])


def _undo(path: Path, write: bool) -> int:
    backup = json.loads(path.read_text(encoding="utf-8"))
    versions = {str(r["id"]): int(r["version"]) for r in data.posts_made_by(cc.BY)}
    undo, left = cc.notes_undo(backup, versions)
    print(
        json.dumps(
            {"posts_to_put_back": len(undo), "changed_since_put_back_by_hand": left}, indent=2
        )
    )
    if not write:
        print("Rehearsal only: nothing was written. Add --write after the owner's yes.")
        return 0
    titles = {str(b["post_id"]): str(b["title"]) for b in backup}
    refused = [titles[pid] for pid, body in undo if _save(pid, body) is None]
    print(f"Put back {len(undo) - len(refused)} posts.")
    for title in refused:
        print(f"Refused (changed meanwhile): put back by hand: {title}")
    return 1 if refused or left else 0


def _arguments() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--write", action="store_true", help="write (after the owner's yes)")
    p.add_argument("--undo", type=Path, help="a backup file from data/undo/ to put back")
    return p.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())

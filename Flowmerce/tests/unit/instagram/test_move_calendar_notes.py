"""scripts/move_calendar_notes.py: the Notes move's own steps (owner, 18 Dec 2026; plan
docs/plans/instagram-calendar-sheet-gaps.md): the calendars are read from the import's first day,
and the backup lists only posts the move saved, with the version each save left, so --undo never
touches a post the move did not change. No database: the save is passed in."""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from flowmerce.modules.instagram import content_calendars as cc

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(SCRIPTS))  # the script reads the import script's calendar reader
spec = importlib.util.spec_from_file_location(
    "move_calendar_notes", SCRIPTS / "move_calendar_notes.py"
)
assert spec and spec.loader
script = importlib.util.module_from_spec(spec)
sys.modules["move_calendar_notes"] = script
spec.loader.exec_module(script)


def a_move(post_id: str, version: int = 1) -> cc.NotesMove:
    return cc.NotesMove(
        post_id=post_id,
        title=f"Post {post_id}",
        format="reel",
        version=version,
        change={"props": "Linen samples", "notes": "Objective: Saves"},
        moved=("Props",),
        kept=(),
    )


ROWS = {"p1": {"notes": "Props: Linen samples\n\nObjective: Saves"}, "p2": {"notes": "Props: x"}}


def test_the_calendars_are_read_from_the_imports_first_day_on_any_later_day() -> None:
    asked: list[date] = []

    script.calendar_posts(lambda first: asked.append(first) or [])

    assert asked == [date(2026, 12, 18)]


def test_the_backup_lists_only_the_posts_saved_with_the_version_each_save_left(
    tmp_path: Path,
) -> None:
    saved: list[tuple[str, dict[str, Any]]] = []

    def save(post_id: str, body: dict[str, Any]) -> int | None:
        saved.append((post_id, body))
        return None if post_id == "p2" else 7  # p2 was changed meanwhile

    backup = tmp_path / "backup.json"
    refused = script.move([a_move("p1"), a_move("p2")], ROWS, save, backup)

    assert refused == ["Post p2"]
    assert json.loads(backup.read_text(encoding="utf-8")) == [
        {
            "post_id": "p1",
            "title": "Post p1",
            "notes": "Props: Linen samples\n\nObjective: Saves",
            "fields": ["props"],
            "version": 7,
        }
    ]
    assert saved[0] == ("p1", {"props": "Linen samples", "notes": "Objective: Saves", "version": 1})


def test_a_post_refused_by_the_move_is_never_undone(tmp_path: Path) -> None:
    backup = tmp_path / "backup.json"
    script.move(
        [a_move("p1"), a_move("p2")], ROWS, lambda pid, _: None if pid == "p2" else 2, backup
    )

    # p2 was saved once by a teammate meanwhile: it sits at the version a move would have left.
    undo, left = cc.notes_undo(json.loads(backup.read_text(encoding="utf-8")), {"p1": 2, "p2": 2})

    assert [pid for pid, _ in undo] == ["p1"]
    assert left == []


def test_nothing_saved_leaves_no_backup(tmp_path: Path) -> None:
    backup = tmp_path / "backup.json"

    script.move([a_move("p1")], ROWS, lambda *_: None, backup)

    assert not backup.exists()

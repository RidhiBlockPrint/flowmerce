"""Put the brands' content calendars on Instagram > Calendar (owner, 18 Dec 2026; rules:
modules/instagram/content_calendars.py; plan: docs/plans/instagram-calendar.md, section 9). Run from
the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\import_content_calendars.py
        rehearsal: reads the calendars and the database, prints counts, writes nothing
    ... --write
        the import, only after the owner has seen the rehearsal's counts and said yes

* The calendars are read from data/instagram_calendars/ (git-ignored): cpc_2026-12.html and
  cpc_2027-01.html (CPC's Content Studio pages) and ridhi_2026-12_notion.json (Ridhi's Notion table,
  saved on 18 Dec 2026). --first sets the first day read (default: today, the team's date).
* Only adds, never changes: a post already stored (same brand, date and title) is left as the team
  keeps it, so it is safe to run again and needs no backup; a run that adds nothing writes nothing.
  The pillar list gains Festive and seasonal and Brand story and trust through the Lists save
  (version-checked), only if they are missing.
* Errors: a calendar that cannot be read or a database that cannot be read or written stops the
  run with the reason. A run stopped halfway is finished by running it again (steps a stored post is
  missing are added).
* The way back (SQL on the ERP database, flowmerce schema, after counting the rows first; steps go
  with their posts). Posts the team has changed since are listed first and kept unless the owner
  says otherwise; the two pillars are removed on Instagram > Lists:
      select id, title from flowmerce.ig_post
       where created_by = 'import: content calendars' and updated_by <> 'import: content calendars';
      delete from flowmerce.ig_post
       where created_by = 'import: content calendars' and updated_by = 'import: content calendars';
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.instagram import content_calendars as cc  # noqa: E402
from flowmerce.modules.instagram import data, service  # noqa: E402
from flowmerce.modules.instagram.config import TEAM_TIMEZONE  # noqa: E402
from flowmerce.modules.shipping.supabase import SupabaseError  # noqa: E402

FOLDER = ROOT / "data" / "instagram_calendars"


def main() -> int:
    args = _arguments()
    now = datetime.now(UTC)
    first = args.first or datetime.now(ZoneInfo(TEAM_TIMEZONE)).date()
    posts = read_calendars(first)
    page = service.lists_page(now)
    stores = {b: data.store(b) for b in ("ridhi", "cpc")}
    setup = cc.Setup(
        workspace_id=stores["ridhi"]["workspace_id"],
        stores=stores,
        lead_times=page["lead_times"],
        days_off=tuple(page["days_off"]),
        today=date.fromisoformat(page["today"]),
    )
    adds = cc.new_posts(posts, setup, _stored_ids(posts, stores))
    pillars = cc.pillar_list(page["lists"]["pillar"])
    print(
        json.dumps(
            cc.summary(posts, adds, setup.today) | {"pillars_to_add": _added(pillars)}, indent=2
        )
    )
    if not args.write:
        print("Rehearsal only: nothing was written. Add --write after the owner's yes.")
        return 0
    if not adds and pillars is None:
        print("Nothing to add: the calendar already holds these posts.")
        return 0
    if pillars is not None:
        service.save_lists({"pillar": pillars, "lists_version": page["lists_version"]}, cc.BY, now)
    for a in adds:
        _store(a)
    change = {"posts": len(adds), "first_day": first.isoformat()}
    data.add_history(setup.workspace_id, "setting", "content_calendar_import", change, cc.BY)
    print(f"Added {len(adds)} posts to the calendar.")
    return 0


def read_calendars(first: date) -> list[cc.CalendarPost]:
    """The three calendars' days from `first` on (also read by move_calendar_notes.py)."""
    ridhi = json.loads((FOLDER / "ridhi_2026-12_notion.json").read_text(encoding="utf-8"))
    return [
        *cc.read_ridhi_notion(ridhi, first),
        *cc.read_cpc_december(_text("cpc_2026-12.html"), first),
        *cc.read_cpc_january(_text("cpc_2027-01.html"), first),
    ]


def _text(name: str) -> str:
    return (FOLDER / name).read_text(encoding="utf-8")


def _stored_ids(posts: list[cc.CalendarPost], stores: dict[str, dict[str, Any]]) -> set[str]:
    """Ids of the calendar's days already on the calendar (archived posts too)."""
    if not posts:
        return set()
    first, last = min(p.day for p in posts), max(p.day for p in posts)
    rows = data.posts_between([s["id"] for s in stores.values()], first, last)
    return {r["id"] for r in rows}


def _store(a: cc.NewPost) -> None:
    """One post and its steps; a post stored by an earlier, stopped run only gets its steps."""
    try:
        data.insert_post(a.row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
    data.add_missing_steps(a.steps)


def _added(pillars: list[dict[str, Any]] | None) -> list[str]:
    new = {k for k, _, _ in cc.NEW_PILLARS}
    return [p["label"] for p in pillars or [] if p["key"] in new]


def _arguments() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--first", type=date.fromisoformat, help="first day read (YYYY-MM-DD)")
    p.add_argument("--write", action="store_true", help="add the posts (after the owner's yes)")
    return p.parse_args()


if __name__ == "__main__":
    raise SystemExit(main())

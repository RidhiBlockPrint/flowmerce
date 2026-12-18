"""Add the creators and gift rounds from the team's outreach sheets to Instagram > Creators and
Collaborations (owner, 18 Dec 2026; plan: docs/plans/instagram-creator-suggestions.md, 4a). Run from
the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\import_past_creators.py --ridhi FILE --cpc FILE --codes FILE
        rehearsal: reads the sheets and the database, prints counts, writes nothing
    ... --write
        the import, only after the owner has seen the rehearsal's counts and said yes

* Only the columns the import rules name are read (modules/instagram/past_creators.py): phone
  numbers, emails, home addresses and order ids stay in the sheets. Nothing personal is printed:
  the output is counts, plus any line of the owner's codes file that matched no gift round.
* The codes file is a CSV with the columns handle, brand (ridhi or cpc) and code: the discount
  codes the owner confirmed per creator. A code is never matched by guesswork.
* Only adds, never changes: a creator the team already has (by handle or id) keeps its record as
  the team keeps it (its new rounds join it), a creator forgotten at their request is never added
  back, and a round already stored is not sent again. Forget keeps no handle, so a creator the team
  added by hand and forgot cannot be recognised: the rehearsal prints how many were forgotten
  (creators_forgotten_in_flowmerce); above 0, ask the owner before --write. So no backup is needed before it, and it is
  safe to run again; a run that adds nothing writes nothing (no history line).
* Errors: a database that cannot be read or written stops the run with the reason (nothing is half
  hidden); the rehearsal writes nothing, so it is always safe. A run stopped halfway is finished by
  running it again.
* The way back (SQL on the ERP database, flowmerce schema, after counting the rows first): delete
  the imported rounds, then the imported creators that have no round left. Creators the team has
  changed since (updated_by is no longer the import) are listed first and kept unless the owner
  says otherwise:
      select id, handle from flowmerce.ig_creator
       where created_by = 'import: outreach sheets' and updated_by <> 'import: outreach sheets';
      delete from flowmerce.ig_collab
       where created_by = 'import: outreach sheets' and updated_by = 'import: outreach sheets';
      delete from flowmerce.ig_creator c
       where created_by = 'import: outreach sheets' and updated_by = 'import: outreach sheets'
         and not exists (select 1 from flowmerce.ig_collab r where r.creator_id = c.id);
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.instagram import creator_data as cdata  # noqa: E402
from flowmerce.modules.instagram import creator_frame, data  # noqa: E402
from flowmerce.modules.instagram import past_creators as pc  # noqa: E402
from flowmerce.modules.instagram.config import TEAM_TIMEZONE  # noqa: E402

BY = "owner: past creators import"


def main() -> int:
    args = _arguments()
    sheets = {**_workbook(args.ridhi), **_workbook(args.cpc)}
    stores = {b: data.store(b) for b in ("ridhi", "cpc")}
    workspace = stores["ridhi"]["workspace_id"]
    timings = creator_frame.timings_of(data.settings(workspace))
    plan = pc.plan_import(
        sheets,
        _codes(args.codes),
        workspace_id=workspace,
        store_ids={b: s["id"] for b, s in stores.items()},
        today=datetime.now(ZoneInfo(TEAM_TIMEZONE)).date(),
        open_days=pc.open_days_of(timings),
    )
    adds = pc.rows_to_add(plan, _known(workspace, plan))
    forgotten_before = {"creators_forgotten_in_flowmerce": cdata.forgotten_count(workspace)}
    print(json.dumps(pc.summary(plan, adds) | forgotten_before, indent=2))
    if not args.write:
        print("Rehearsal only: nothing was written. Add --write after the owner's yes.")
        return 0
    if not adds.creators and not adds.rounds:
        print("Nothing to add: Flowmerce already holds everything in the sheets.")
        return 0
    cdata.add_creators(adds.creators)
    cdata.add_collabs(adds.rounds)
    change = {"creators": len(adds.creators), "rounds": len(adds.rounds)}
    data.add_history(workspace, "setting", "past_creators_import", change, BY)
    print(f"Added {len(adds.creators)} creators and {len(adds.rounds)} gift rounds.")
    return 0


def _known(workspace: str, plan: pc.ImportPlan) -> pc.Known:
    """What the database already holds of the sheets' creators and rounds."""
    by_handle = cdata.creator_ids_by_handle(workspace, sorted(plan.creators))
    ids = sorted({c["id"] for c in plan.creators.values()} | set(by_handle.values()))
    round_ids, earlier = cdata.known_collabs([r["id"] for r in plan.rounds], ids)
    return pc.Known(
        creator_ids=by_handle,
        stored_ids=frozenset(cdata.stored_creator_ids(ids)),
        forgotten_ids=frozenset(cdata.forgotten_creator_ids(ids)),
        round_ids=frozenset(round_ids),
        earlier_rounds=earlier,
    )


def _arguments() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--ridhi", type=Path, required=True, help="Ridhi's outreach workbook (.xlsx)")
    p.add_argument("--cpc", type=Path, required=True, help="CPC's outreach workbook (.xlsx)")
    p.add_argument("--codes", type=Path, required=True, help="CSV: handle, brand, code")
    p.add_argument("--write", action="store_true", help="add the records (after the owner's yes)")
    return p.parse_args()


def _workbook(path: Path) -> dict[str, list[tuple[Any, ...]]]:
    """The rows of the sheets the import reads, as values (formulas already worked out)."""
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {
            ws.title: [tuple(r) for r in ws.iter_rows(values_only=True)]
            for ws in book.worksheets
            if ws.title in pc.SHEETS
        }
    finally:
        book.close()


def _codes(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [
            {k.strip().lower(): (v or "") for k, v in row.items() if k} for row in csv.DictReader(f)
        ]


if __name__ == "__main__":
    raise SystemExit(main())

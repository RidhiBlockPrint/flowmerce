"""Tick as Delivered, in Flowmerce, the parcels a carrier's own tracking says were delivered.

Owner's rule (30 Nov 2026): a parcel any source calls delivered is closed in Flowmerce, whatever the carrier. Some
parcels have no delivery proof in any database (Amazon parcels shipped before the oldest MCF sheet copy, labels Shopify
never heard about again), but the carrier's public tracking still says Delivered. This script records that answer the
way a person would: a team mark "delivered" on the parcel, with a note that says where the proof came from.

    .venv\\Scripts\\python.exe scripts\\mark_carrier_delivered.py ANSWERS.json            rehearsal: writes nothing
    .venv\\Scripts\\python.exe scripts\\mark_carrier_delivered.py ANSWERS.json --write    the marks

ANSWERS.json: {"TBA333315745970": {"status": "DELIVERED", "delivered": "Sep 23, 2026, 9:59:44 PM"}, ...}, as read from
the carrier's tracking (for Amazon: track.amazon.com, the page each Amazon tracking link opens).

* Only Flowmerce's own team marks are written (flowmerce.set_team_mark -> flowmerce.team_mark). No order, tracking,
  Shopify or Amazon data is changed, and nothing outside the `flowmerce` schema is touched.
* A parcel that is already delivered, or that already has a mark from a person, is left as it is.
* Only "delivered" answers are marked. Lost, undeliverable, attempted or still moving parcels are listed, not marked.
* Safe to run again: a parcel marked before is "already marked".
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.shipping.config import shipping_config  # noqa: E402
from flowmerce.modules.shipping.supabase import SupabaseClient  # noqa: E402

CHECKER = (
    "Amazon tracking check"  # marked_by on these marks (copy_team_data.py keeps them at the switch)
)
NEW_SCHEMA = "flowmerce"


EARLY_DAYS = 10  # a delivery this many days before the ship date is not this parcel's


def _days_between(earlier: str, later: str) -> int:
    return (datetime.fromisoformat(later) - datetime.fromisoformat(earlier)).days


def delivered(answer: dict[str, Any]) -> bool:
    return str(answer.get("status") or "").replace("_", "").upper() == "DELIVERED"


def when(answer: dict[str, Any]) -> str | None:
    """The carrier's delivery date as YYYY-MM-DD ("Sep 23, 2026, 9:59:44 PM" -> "2026-09-23"), or None."""
    text = str(answer.get("delivered") or "").strip()
    for fmt in ("%b %d, %Y, %I:%M:%S %p", "%b %d, %Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def note_for(answer: dict[str, Any], today: str) -> str:
    on = when(answer)
    return (
        f"Amazon's own tracking (track.amazon.com) says Delivered{' on ' + on if on else ''}. "
        f"Ticked by the Amazon tracking check on {today}."
    )


def plan(
    answers: dict[str, dict[str, Any]],
    tracking: list[dict[str, Any]],
    marks: dict[str, dict[str, Any]],
    today: str,
) -> tuple[list[dict[str, Any]], Counter[str], list[tuple[str, str]]]:
    """(marks to write, what happened to each answer, the parcels the carrier did NOT deliver)."""
    by_number: dict[str, list[dict[str, Any]]] = {}
    for t in tracking:
        by_number.setdefault(str(t["tracking_number"]).upper(), []).append(t)
    todo: list[dict[str, Any]] = []
    seen: Counter[str] = Counter()
    other: list[tuple[str, str]] = []
    for number, answer in sorted(answers.items()):
        if not delivered(answer):
            other.append((number, str(answer.get("status") or answer.get("err") or "no answer")))
            seen["carrier says not delivered (listed, not marked)"] += 1
            continue
        rows = by_number.get(number.upper(), [])
        if not rows:
            seen["not a Shopify tracking number in the new database (nothing to tick)"] += 1
            continue
        on = when(answer)
        for t in rows:
            m = marks.get(str(t["id"]))
            shipped = str(t.get("shipped_at") or "")[:10]
            if t.get("status") == "delivered":
                seen["already delivered in the data"] += 1
            elif on and shipped and _days_between(on, shipped) > EARLY_DAYS:
                # Amazon re-uses old numbers: a delivery long before this parcel shipped is someone else's (Shopify
                # often records an Amazon fulfilment a day or two after Amazon delivered it, so a short gap is fine)
                other.append(
                    (
                        number,
                        f"Delivered on {on}, but this parcel shipped on {shipped}: check by hand",
                    )
                )
                seen["delivery date is before the ship date (listed, not marked)"] += 1
            elif m and m.get("marked_by") == CHECKER:
                seen["already marked by this check"] += 1
            elif m and m.get("mark"):
                seen["has a person's mark (left as it is)"] += 1
            else:
                todo.append(
                    {
                        "p_tracking_id": str(t["id"]),
                        "p_mark": "delivered",
                        "p_note": note_for(answer, today),
                        "p_by": CHECKER,
                        "_number": number,
                    }
                )
                seen["to tick as Delivered"] += 1
    return todo, seen, other


def _rows(c: SupabaseClient, table: str, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    offset = 0
    while True:
        page = c.select(table, params, offset=offset, limit=1000).rows
        out += page
        if len(page) < 1000:
            return out
        offset += 1000


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("answers", type=Path)
    ap.add_argument(
        "--write", action="store_true", help="write the marks (default: rehearsal, writes nothing)"
    )
    args = ap.parse_args()
    cfg = shipping_config()
    if cfg.schema != NEW_SCHEMA:
        raise SystemExit(
            f"This folder's .env must point at the new database (SHIPPING_SCHEMA={NEW_SCHEMA})."
        )
    answers = {
        k.strip().upper(): v
        for k, v in json.loads(args.answers.read_text(encoding="utf-8")).items()
    }
    c = SupabaseClient(cfg)
    numbers = sorted(answers)
    tracking: list[dict[str, Any]] = []
    for i in range(0, len(numbers), 100):
        batch = ",".join(f'"{n}"' for n in numbers[i : i + 100])
        tracking += [
            {**t, "id": t["tracking_id"]}
            for t in _rows(
                c,
                "shipment_list",  # Flowmerce's own view of the parcels (has the ship date)
                [
                    ("select", "tracking_id,tracking_number,status,shipped_at"),
                    ("tracking_number", f"in.({batch})"),
                ],
            )
            if t.get("tracking_id")
        ]
    ids = [str(t["id"]) for t in tracking]
    marks: dict[str, dict[str, Any]] = {}
    for i in range(0, len(ids), 100):
        for m in _rows(
            c,
            "team_mark",
            [
                ("select", "tracking_id,mark,marked_by"),
                ("tracking_id", f"in.({','.join(ids[i : i + 100])})"),
            ],
        ):
            marks[str(m["tracking_id"])] = m
    today = datetime.now(UTC).date().isoformat()
    todo, seen, other = plan(answers, tracking, marks, today)
    print(
        "WRITE" if args.write else "REHEARSAL (nothing is written)",
        f"- {len(answers)} carrier answers",
    )
    for what, n in seen.most_common():
        print(f"  {n:4}  {what}")
    if other:
        print("  the carrier did not deliver these (for the team to look at):")
        for number, status in other:
            print(f"        {number}  {status}")
    if args.write:
        done = 0
        for t in todo:
            c.rpc("set_team_mark", {k: v for k, v in t.items() if not k.startswith("_")})
            done += 1
        print(f"Ticked {done} parcels as Delivered.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

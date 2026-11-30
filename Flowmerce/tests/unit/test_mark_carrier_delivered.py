"""scripts/mark_carrier_delivered.py: tick as Delivered (a Flowmerce team mark) the parcels the
carrier's own tracking says were delivered. No network: the plan is a pure function."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "mark_carrier_delivered.py"
spec = importlib.util.spec_from_file_location("mark_carrier_delivered", SCRIPT)
assert spec and spec.loader
mark = importlib.util.module_from_spec(spec)
sys.modules["mark_carrier_delivered"] = mark
spec.loader.exec_module(mark)


def test_only_carrier_deliveries_are_ticked_and_people_s_marks_are_kept() -> None:
    answers = {
        "TBA1": {"status": "DELIVERED", "delivered": "Sep 23, 2026, 9:59:44 PM"},  # ticked
        "TBA2": {"status": "Delivered", "delivered": None},  # the newer spelling: ticked, no date
        "TBA3": {"status": "Lost"},  # not delivered: listed only
        "TBA4": {"status": "DELIVERED"},  # a person already marked it: left as it is
        "TBA5": {"status": "DELIVERED"},  # already delivered in the data
        "TBA6": {"status": "DELIVERED"},  # ticked by an earlier run
        "TBA7": {"status": "DELIVERED"},  # not a Shopify tracking number here
        "TBA8": {
            "status": "DELIVERED",
            "delivered": "Jan 14, 2026, 9:16:05 PM",
        },  # months before it shipped: a re-used number
        "TBA9": {
            "status": "Delivered",
            "delivered": "Nov 29, 2026, 11:43:00 PM",
        },  # Shopify a day late
    }
    tracking = [
        {"id": "t1", "tracking_number": "TBA1", "status": "pending"},
        {"id": "t2", "tracking_number": "tba2", "status": "in_transit"},
        {"id": "t3", "tracking_number": "TBA3", "status": "in_transit"},
        {"id": "t4", "tracking_number": "TBA4", "status": "pending"},
        {"id": "t5", "tracking_number": "TBA5", "status": "delivered"},
        {"id": "t6", "tracking_number": "TBA6", "status": "pending"},
        {
            "id": "t8",
            "tracking_number": "TBA8",
            "status": "pending",
            "shipped_at": "2026-08-03T10:00:00+00:00",
        },
        {
            "id": "t9",
            "tracking_number": "TBA9",
            "status": "in_transit",
            "shipped_at": "2026-11-30T08:00:00+00:00",
        },
    ]
    marks = {
        "t4": {"tracking_id": "t4", "mark": "in_transit", "marked_by": "asha@example.com"},
        "t6": {"tracking_id": "t6", "mark": "delivered", "marked_by": mark.CHECKER},
    }
    todo, seen, other = mark.plan(answers, tracking, marks, "2026-11-30")
    assert [(t["p_tracking_id"], t["p_mark"], t["p_by"]) for t in todo] == [
        ("t1", "delivered", mark.CHECKER),
        ("t2", "delivered", mark.CHECKER),
        ("t9", "delivered", mark.CHECKER),  # a day "before" Shopify's ship date is fine
    ]
    assert todo[0]["p_note"] == (
        "Amazon's own tracking (track.amazon.com) says Delivered on 2026-09-23. "
        "Ticked by the Amazon tracking check on 2026-11-30."
    )
    assert (
        "Delivered." in todo[1]["p_note"] and " on 20" not in todo[1]["p_note"].split("Ticked")[0]
    )
    assert (
        seen["has a person's mark (left as it is)"] == 1
        and seen["already delivered in the data"] == 1
    )
    assert seen["already marked by this check"] == 1
    assert other == [
        ("TBA3", "Lost"),
        ("TBA8", "Delivered on 2026-01-14, but this parcel shipped on 2026-08-03: check by hand"),
    ]
    assert seen["not a Shopify tracking number in the new database (nothing to tick)"] == 1

"""The arrival date Flowmerce fills in from Amazon's delivery (modules/instagram/gift_arrivals.py;
owner, 24 Dec 2026): once, in the store's own time zone, and never over a person's answer. Made-up
gifts, an in-memory database; no network."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import pytest
from tests.unit.instagram.test_creator_work import date_stages
from tests.unit.instagram.test_gift_send import (
    FakeAmazon,
    SendDb,
    amazon,  # noqa: F401  (fixture)
    db,  # noqa: F401  (fixture)
    round_row,
    send,
    stored,
)
from tests.unit.instagram.test_gift_service import round_with_quilt
from tests.unit.instagram.test_service import NOW

from flowmerce.modules.instagram import data, gift_arrivals, gift_jobs
from flowmerce.modules.instagram import gift_data as gdata

LATER = NOW + timedelta(days=6)
# 03:30 UTC on 22 Dec is still 21 Dec in the store's New York.
DELIVERED = "2026-12-22T03:30:00+00:00"


@pytest.fixture
def sent(db: SendDb, amazon: FakeAmazon) -> SendDb:  # noqa: F811
    """One gift with Amazon, its round dated Gift sent 16 Dec."""
    send(round_with_quilt(db))
    return db


def parcel(db: SendDb, **changes: Any) -> None:  # noqa: F811
    row = {
        "order_id": stored(db)["id"],
        "order_status": "COMPLETE",
        "package_number": len(db.tables.get(gdata.PARCEL, [])),
        "tracking_status": "DELIVERED",
        "delivered_at": DELIVERED,
        **changes,
    }
    db.tables.setdefault(gdata.PARCEL, []).append(row)


def arrival(db: SendDb) -> Any:  # noqa: F811
    return round_row(db)["stages"].get("arrival_checked")


def test_a_delivered_gift_dates_its_round_once_in_the_stores_time_zone(sent: SendDb) -> None:
    parcel(sent)

    assert gift_arrivals.fill(LATER) == 1
    version = round_row(sent)["version"]
    assert gift_arrivals.fill(LATER) == 0

    assert arrival(sent) == {"on": "2026-12-21"}
    assert round_row(sent)["stage"] == "arrival_checked"
    assert round_row(sent)["version"] == version


def test_a_gift_in_two_parcels_arrives_with_the_last_one(sent: SendDb) -> None:
    parcel(sent)
    parcel(sent, tracking_status="IN_TRANSIT", delivered_at=None)
    assert gift_arrivals.fill(LATER) == 0

    sent.tables[gdata.PARCEL][1] |= {
        "tracking_status": "DELIVERED",
        "delivered_at": "2026-12-22T18:00:00+00:00",
    }
    assert gift_arrivals.fill(LATER) == 1

    assert arrival(sent) == {"on": "2026-12-22"}


@pytest.mark.parametrize("answer", ["2026-12-20", True])
def test_what_a_person_answered_is_never_changed(sent: SendDb, answer: Any) -> None:
    before = date_stages(round_row(sent), arrival_checked=answer)["stages"]
    parcel(sent)

    assert gift_arrivals.fill(LATER) == 0
    assert round_row(sent)["stages"] == before


def test_a_filled_date_somebody_cleared_stays_cleared(sent: SendDb) -> None:
    parcel(sent)
    gift_arrivals.fill(LATER)
    date_stages(round_row(sent), arrival_checked=None)

    assert gift_arrivals.fill(LATER) == 0
    assert arrival(sent) is None


def test_a_round_without_a_gift_sent_date_is_left_alone(sent: SendDb) -> None:
    date_stages(round_row(sent), gift_sent=None)
    parcel(sent)

    assert gift_arrivals.fill(LATER) == 0


def test_nothing_delivered_lately_reads_no_gifts(sent: SendDb) -> None:
    parcel(sent)
    sent.calls.clear()

    assert gift_arrivals.fill(LATER + timedelta(days=30)) == 0

    assert sent.calls == [("GET", gdata.PARCEL)]


def test_the_job_fills_the_date_and_its_history_line(sent: SendDb) -> None:
    parcel(sent)

    gift_jobs.run_round(LATER)

    assert arrival(sent) == {"on": "2026-12-21"}
    changes = [h["change"] for h in data.history([round_row(sent)["id"]])]
    assert {"gift_order": stored(sent)["order_ref"], "arrived": "2026-12-21"} in changes


def test_a_failed_read_is_logged_and_the_clean_up_still_runs(
    sent: SendDb, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    cleaned: list[str] = []
    monkeypatch.setattr(gift_jobs, "_cleaned_on", None)
    monkeypatch.setattr(gift_jobs, "_cleaned", lambda what, *a: bool(cleaned.append(what)) or True)
    monkeypatch.setattr(gdata, "parcels_delivered_since", _down)

    with caplog.at_level(logging.WARNING):
        gift_jobs.run_round(LATER)

    assert "filling in arrival dates failed" in caplog.text
    assert cleaned == ["held addresses", "address links"]


def _down(moment: str) -> list[dict[str, Any]]:
    raise data.SupabaseError("unavailable", "down")

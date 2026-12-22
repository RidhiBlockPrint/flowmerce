"""Gifts to creators never count as customers' orders (owner, 22 Dec 2026): Amazon's packages of a
gift are dropped where Shipping reads them, so no list, count, data-source line or figure has one."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest
from tests.unit.shipping.test_order_desk import NOW, parcel, unsent

from flowmerce.modules.shipping import amazon_mcf, board, mcf_sync

GIFT = "RBP-GIFT-20261220-01"


def package(sfo_id: str, **changes: Any) -> dict[str, Any]:
    """One parcel Amazon sent and delivered. It names customer order #1, the worst case for a gift."""
    return {
        "store": "RBP",
        "sfo_id": sfo_id,
        "displayable_order_id": "1",
        "order_status": "Processing",
        "received_at": (NOW - timedelta(days=9)).isoformat(),
        "package_key": f"{sfo_id}-1",
        "tracking_number": f"TBA-{sfo_id}",
        "carrier_code": "AMZL",
        "tracking_status": "DELIVERED",
        "delivered_at": (NOW - timedelta(days=1)).isoformat(),
        "shipped_at": (NOW - timedelta(days=8)).isoformat(),
        **changes,
    }


def test_a_gift_is_dropped_and_every_customers_package_kept(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [package("#8870"), package(GIFT), package("CPC-GIFT-20261220-02"), package("Sofi Moon")]
    monkeypatch.setattr(amazon_mcf, "_read", lambda columns: rows)
    monkeypatch.setattr(amazon_mcf, "_aftn_links", list)

    kept = amazon_mcf.load() or []

    assert [p["sfo_id"] for p in kept] == ["#8870", "Sofi Moon"]


def test_the_board_the_figures_and_analytics_are_the_same_with_and_without_a_gift(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(amazon_mcf, "_aftn_links", list)
    # "Next sync at" reads the real clock, so it would differ between the two builds below.
    monkeypatch.setattr(mcf_sync, "next_run", lambda now, last_ok: NOW)

    def answers(rows: list[dict[str, Any]]) -> list[Any]:
        monkeypatch.setattr(amazon_mcf, "_read", lambda columns: rows)
        customers = [parcel(), unsent(row_id="o2", order_id=2, order_name="#R2")]
        ds = board.build("all", NOW, board.Snapshot(customers, [], NOW, mcf=amazon_mcf.load()))
        envelope = board.envelope(ds)
        return [
            envelope,
            board.summary(ds),
            board.analytics(ds, 30),
            board.checks(ds),
            board.list_rows(ds),
            board.find_orders(ds, "GIFT"),
        ]

    assert answers([package(GIFT)]) == answers([])

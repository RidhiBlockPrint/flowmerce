r"""Fill Shopify's payment status (PAID / REFUNDED / ...) on orders already in ops.shopify_orders, once.

Needs db/central/122_shipping_financial_status.sql to have been run. New and changed orders get the status from the
normal Shopify read; this fills the orders stored before that. Reads the last 130 days of orders per store.

Default is a DRY RUN: it reads Shopify and prints counts per status, and writes nothing. With --write it saves the
statuses; the next refresh (every 15 minutes, or "Refresh now") moves refunded orders out of the active lists.
Prints counts only, never keys or customer data.

Usage: .venv\Scripts\python.exe scripts\shipping_financial_backfill.py [--write] [--store RBP|CPC]
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flowmerce.modules.shipping import shopify_source  # noqa: E402
from flowmerce.modules.shipping.shopify_source import _gql_for, _iso, _num  # noqa: E402

DAYS = 130
QUERY = """query($q: String!, $after: String) { orders(first: 250, after: $after, query: $q) {
  pageInfo { hasNextPage endCursor } nodes { legacyResourceId displayFinancialStatus } } }"""


def statuses(store: str) -> dict[str, list[int]]:
    gql = _gql_for(store)
    q = f"created_at:>='{_iso(datetime.now(UTC) - timedelta(days=DAYS))}'"
    by: dict[str, list[int]] = defaultdict(list)
    after = None
    while True:
        d = gql(QUERY, {"q": q, "after": after})["orders"]
        for n in d["nodes"]:
            i = _num(n.get("legacyResourceId"))
            if i and n.get("displayFinancialStatus"):
                by[n["displayFinancialStatus"]].append(i)
        if not d["pageInfo"]["hasNextPage"]:
            return by
        after = d["pageInfo"]["endCursor"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="save the statuses (default: dry run, writes nothing)")
    ap.add_argument("--store", choices=sorted(shopify_source.STORE_BRAND), help="one store only (default: both)")
    a = ap.parse_args()
    c = shopify_source.client() if a.write else None
    for store in [a.store] if a.store else sorted(shopify_source.STORE_BRAND):
        by = statuses(store)
        print(store, {k: len(v) for k, v in sorted(by.items())})
        if c:
            for status, ids in by.items():
                for k in range(0, len(ids), 200):
                    c.update("shopify_orders", [("id", f"in.({','.join(map(str, ids[k:k + 200]))})")],
                             {"financial_status": status})
            print(store, "saved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

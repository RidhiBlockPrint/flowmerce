"""Copy ad figures older than each ad account's first copy, once (owner, 8 Dec 2026).

The hourly Ads sync only reads recent days after an account's first copy, which on the new database
started on 1 Jun 2026. This reads the missing days of every configured Meta and Google Ads account
from --since up to the day before its stored history starts. The rules are in
src/flowmerce/modules/ads/backfill.py.

Run from the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\ads_backfill.py --since 2025-12-01           dry run: reads, writes nothing
    .venv\\Scripts\\python.exe scripts\\ads_backfill.py --since 2025-12-01 --write   saves the missing days

Read-only toward Meta and Google. It prints, per account: the stored first day, the missing days,
the rows and the spend (in the account's own currency) the platform has for them. It never prints a
token or customer data. Exit codes: 0 = every account finished (or had nothing missing),
2 = an account failed or was busy (run it again a few minutes later).
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.ads.backfill import backfill_google, backfill_meta  # noqa: E402
from flowmerce.modules.ads.config import BRANDS  # noqa: E402

FINISHED = ("dry_run", "saved", "nothing_missing", "not_configured")
Backfill = Callable[..., dict[str, Any]]


def main(
    argv: list[str] | None = None, runs: tuple[Backfill, ...] = (backfill_meta, backfill_google)
) -> int:
    """Back-fill (or, without --write, rehearse) every brand's accounts; `runs` is for tests."""
    ap = argparse.ArgumentParser(description="Copy ad figures older than each account's first copy")
    ap.add_argument(
        "--since", required=True, type=date.fromisoformat, help="first day to copy, YYYY-MM-DD"
    )
    ap.add_argument(
        "--write", action="store_true", help="save (without it: dry run, nothing written)"
    )
    args = ap.parse_args(argv)
    print("Saving the missing days." if args.write else "Dry run: nothing is written.")
    results = [run(brand, args.since, write=args.write) for brand in BRANDS for run in runs]
    for r in results:
        print(line(r))
    return 0 if all(r["state"] in FINISHED for r in results) else 2


def line(r: dict[str, Any]) -> str:
    """One account's result as one line."""
    who = f"{r['brand']} {r['platform']}:"
    if r["state"] == "not_configured":
        return f"{who} not set in .env, skipped"
    if r["state"] == "nothing_missing":
        return f"{who} stored from {r['first_day']}, nothing missing"
    days = f"{r['from']} to {r['to']} (stored from {r['first_day']})"
    figures = f"{r['rows']} rows, spend {r['spend']:,.2f}"
    if r["state"] == "locked":
        return f"{who} {days}: another sync is running, try again in a few minutes"
    if r["state"] == "failed":
        return f"{who} {days}: stopped after {figures}: {r['error']}"
    verb = "saved" if r["state"] == "saved" else "would save"
    return f"{who} {days}: {verb} {figures}"


if __name__ == "__main__":
    raise SystemExit(main())

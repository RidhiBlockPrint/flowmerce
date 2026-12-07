"""Copy the SEO & Blog module's data (local SQLite, data/blog-ops.sqlite) into the ERP database's
`flowmerce` schema by hand. The same copy runs by itself every 15 minutes when SEO_ERP_COPY=true
(src/flowmerce/modules/seo/services/erp_copy.py, which explains the rules).

Run from the Flowmerce folder:

    .venv\\Scripts\\python.exe scripts\\copy_seo_to_erp.py            rehearsal: reads both, writes nothing
    .venv\\Scripts\\python.exe scripts\\copy_seo_to_erp.py --write    the copy (every row, not only changes)

The SQLite file is opened read-only.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flowmerce.modules.seo.services.erp_copy import build, erp_stores, send  # noqa: E402
from flowmerce.modules.shipping.config import shipping_config  # noqa: E402
from flowmerce.modules.shipping.supabase import SupabaseClient  # noqa: E402

SQLITE = ROOT / "data" / "blog-ops.sqlite"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="copy (without it: rehearsal, nothing written)")
    args = ap.parse_args()

    cfg = shipping_config()
    if cfg.schema != "flowmerce":
        raise SystemExit("This folder's .env must point at the ERP database (SHIPPING_SCHEMA=flowmerce).")
    erp = SupabaseClient(cfg)
    stores = erp_stores(erp)
    if not {"RBP", "CPC"} <= stores.keys():
        raise SystemExit(f"The ERP database does not have both stores (found {sorted(stores)}).")

    db = sqlite3.connect(f"file:{SQLITE.as_posix()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    plan = build(lambda sql: [dict(r) for r in db.execute(sql)], stores)

    print("WRITING" if args.write else "REHEARSAL (nothing is written)")
    for t in plan.tables:
        before = erp.select(t.name, [("select", "store_id")], count=True, limit=1).total
        print(f"  {t.name:26} {len(t.rows):6} rows to copy   (ERP has {before} now)")
    for n in plan.notes:
        print("  note:", n)
    if args.write:
        send(erp, plan.tables)
        print("Done. After:")
        for t in plan.tables:
            print(f"  {t.name:26} {erp.select(t.name, [('select', 'store_id')], count=True, limit=1).total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

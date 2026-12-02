"""Copy Creative Strategist's tags from the OLD Flowmerce database to the NEW one (schema `flowmerce`).

Run from the Flowmerce folder whose .env points at the NEW database, after new-database-sql/creative_tags.sql:

    .venv\\Scripts\\python.exe scripts\\copy_creative_tags.py              rehearsal: reads both, writes nothing
    .venv\\Scripts\\python.exe scripts\\copy_creative_tags.py --write      the copy (after the rehearsal was checked)
    ... --details FILE                                                     also save every row it would add / change
                                                                           / remove to FILE (JSON, no keys in it)

What is copied (old schema `creative` -> new `flowmerce`), for stores RBP and CPC:
    product     -> creative_product      every product with its print / colour / category / season tags, and
                                         whether a person confirmed them (the hand review is not lost)
    ad_tag      -> creative_ad_tag       every ad's tags (ad_id is the platform's ad id on both sides)
    season      -> creative_season       the season calendar
    rule        -> creative_rule         the winner / loser thresholds
    collection  -> creative_collection   Shopify collections
Designer briefs are not copied: they hang off saved concepts, whose ids change in the copy (copy_team_data.py).

It works like copy_team_data.py and uses its connections and comparing: the old database is only ever read, its
address and key come from the live app's .env and are never printed, and the new database ends up with exactly the
old one's rows (adding, changing and removing). An old table that cannot be read is skipped, never treated as
empty. Safe to run again: a second run only does what changed since.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from copy_team_data import (  # noqa: E402 - the team data copy's own helpers
    BRAND_STORE,
    Stores,
    Target,
    all_rows,
    apply,
    connect,
    details,
    in_stores,
    read_old,
    report,
    skipped,
)

from flowmerce.modules.shipping.supabase import SupabaseError  # noqa: E402

PRODUCT_FIELDS = (
    "title", "product_type", "image_url", "url", "active", "print", "color", "category",
    "season_fit", "source", "confirmed", "note", "model", "synced_at", "tagged_at",
)
AD_TAG_FIELDS = (
    "hook_type", "hook_text", "visual_style", "print", "color", "category", "product_handle",
    "source", "confirmed", "note", "model", "updated_at",
)
RULE_FIELDS = (
    "min_spend", "min_impressions", "target_roas", "breakeven_roas", "updated_by", "updated_at",
)


def _mirror(
    old: dict[str, Any],
    new: Any,
    stores: Stores,
    *,
    old_table: str,
    table: str,
    label: str,
    order: str,
    key: tuple[str, ...],
    fields: tuple[str, ...],
    bulk: bool = False,
) -> Target:
    """One old `creative` table as the new table should hold it: the store code becomes the store's ids."""
    rows = read_old(old["creative"], old_table, [("select", "*"), ("order", order)])
    if isinstance(rows, str):
        return skipped(table, label, rows)
    desired: list[dict[str, Any]] = []
    problems: list[str] = []
    for r in rows:
        ids = stores.ids(str(r.get("store")))
        if ids is None:
            problems.append(f"{old_table} row of unknown store {r.get('store')}")
            continue
        desired.append({**ids, **{k: r.get(k) for k in key if k != "store"},
                        **{f: r.get(f) for f in fields}})
    existing = all_rows(new, table, [("select", "*"), in_stores(stores)])
    pk = tuple("store_id" if k == "store" else k for k in key)
    return Target(
        table, label, desired, existing, lambda r: tuple(str(r.get(k)) for k in pk), fields,
        pk=pk, problems=problems, bulk=bulk,
    )


def products_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    return _mirror(old, new, stores, old_table="product", table="creative_product",
                   label="Creative products and their tags", order="store.asc,handle.asc",
                   key=("store", "handle"), fields=PRODUCT_FIELDS, bulk=True)


def ad_tags_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    return _mirror(old, new, stores, old_table="ad_tag", table="creative_ad_tag",
                   label="Creative ad tags", order="ad_id.asc", key=("ad_id",),
                   fields=AD_TAG_FIELDS, bulk=True)


def seasons_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    return _mirror(old, new, stores, old_table="season", table="creative_season",
                   label="Creative season calendar", order="store.asc,season.asc",
                   key=("store", "season"), fields=("start_mmdd", "end_mmdd"))


def rules_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    return _mirror(old, new, stores, old_table="rule", table="creative_rule",
                   label="Creative winner / loser rules", order="store.asc", key=("store",),
                   fields=RULE_FIELDS)


def collections_target(old: dict[str, Any], new: Any, stores: Stores) -> Target:
    return _mirror(old, new, stores, old_table="collection", table="creative_collection",
                   label="Creative collections", order="store.asc,handle.asc",
                   key=("store", "handle"), fields=("title", "product_handles", "synced_at"))


BUILDERS: list[Callable[[dict[str, Any], Any, Stores], Target]] = [
    rules_target,
    seasons_target,
    collections_target,
    products_target,
    ad_tags_target,
]


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--write", action="store_true", help="copy for real (default: rehearsal, writes nothing)"
    )
    parser.add_argument(
        "--details", type=Path, help="save every row it would add / change / remove (JSON)"
    )
    args = parser.parse_args()
    old, new = connect(args.write)
    stores = Stores(
        {
            r["code"]: r
            for r in all_rows(new, "store", [("select", "id,workspace_id,code,timezone")])
            if r["code"] in BRAND_STORE.values()
        }
    )
    if len(stores.rows) != 2:
        raise SystemExit(
            "The new database does not have both stores (RBP and CPC). Nothing was done."
        )
    print(
        "COPY" if args.write else "REHEARSAL (nothing is written)",
        "- Creative tags, old database -> new database",
    )
    done: list[Target] = []
    for build in BUILDERS:
        t = build(old, new, stores).plan()
        if args.write and not t.skipped:
            try:
                apply(new, t)
            except SupabaseError as e:
                t.problems.append(f"the copy stopped here: {e.message[:200]}")
                print(report(t))
                done.append(t)
                break
        print(report(t))
        done.append(t)
    if args.details:
        args.details.write_text(
            json.dumps([details(t) for t in done], indent=2, default=str), encoding="utf-8"
        )
        print(f"Details: {args.details}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

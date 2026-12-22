"""Creative on the new database: the same calls, the new tables.

Creative's code reads and writes its tables by their old names and keys them by the store code
(`product`, `store=RBP`). On the new database (schema `flowmerce`,
new-database-sql/creative_tags.sql) the tables carry a `creative_` prefix and are keyed by
`store_id` (uuid) with a `workspace_id` beside it. Rather than fork every call, Creative's
client on the new database is this subclass:

- a table name in TABLES is swapped for its new name;
- a `store=eq.CODE` filter becomes `store_id=eq.<uuid>`, and `store` in `on_conflict` `store_id`;
- a written row's `store` becomes `workspace_id` + `store_id`;
- a read row gets its `store` code back, so callers see what they saw before.

Tables not in TABLES (creative_concept, ads_*, store) pass through untouched: the code that uses
them already speaks the new design.
"""

from __future__ import annotations

from typing import Any

from ..shipping.supabase import Page, SupabaseClient, SupabaseError
from .config import STORE_BRAND

TABLES: dict[str, str] = {
    "product": "creative_product",
    "ad_tag": "creative_ad_tag",
    "ad_maker": "creative_ad_maker",  # who made each ad (makers.py)
    "season": "creative_season",
    "rule": "creative_rule",
    "collection": "creative_collection",
    "brief": "creative_brief",
    "concept": "creative_concept",
    "version": "creative_version",
    "version_history": "creative_version_history",
    "card": "creative_card",  # the To make board (cards.py)
    "card_history": "creative_card_history",
    "review": "creative_review",  # the stores' reviews, without the customer (reviews.py)
    "review_theme": "creative_review_theme",  # why people buy, by product type (review_themes.py)
    "video": "creative_video",  # what happens in an ad's video (video_details.py)
}
# What Winners judges and labels ads by. Every save of one is counted, whoever makes it (a person on
# any page, Claude in the background), so a page kept in memory is worked out again after it.
JUDGED_BY = frozenset({"ad_tag", "rule", "season", "product", "collection"})
_judging_saves = 0


def judging_saves() -> int:
    """How often this process saved something Winners shows: part of its kept answer's name."""
    return _judging_saves


def _saved(table: str) -> None:
    global _judging_saves
    if table in JUDGED_BY:
        _judging_saves += 1


# creative_brief has no store of its own (it hangs off creative_concept); concept rows are written
# by service.save_concept with their ids already set.
_NO_STORE = {"creative_brief"}


class NewDbCreative(SupabaseClient):
    """Creative's Supabase client on the new database (see the module docstring)."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._by_code: dict[str, dict[str, str]] = {}
        self._by_id: dict[str, str] = {}

    # ------------------------------------------------------------------ the store's ids
    def _ids(self, code: str) -> dict[str, str]:
        hit = self._by_code.get(code)
        if hit is not None:
            return hit
        if code not in STORE_BRAND:
            raise SupabaseError("bad_request", f"Unknown store {code!r}.")
        rows = super().select(
            "store", [("select", "id,workspace_id,code"), ("code", f"eq.{code}")], limit=1
        ).rows
        if not rows:
            raise SupabaseError(
                "not_found", f"Store {code} is not set up in the new database (flowmerce.store)."
            )
        ids = {"store_id": str(rows[0]["id"]), "workspace_id": str(rows[0]["workspace_id"])}
        self._by_code[code] = ids
        self._by_id[ids["store_id"]] = code
        return ids

    # ------------------------------------------------------------------ translation
    @staticmethod
    def _table(table: str) -> str:
        return TABLES.get(table, table)

    def _params(
        self, table: str, params: dict[str, str] | list[tuple[str, str]] | None
    ) -> list[tuple[str, str]]:
        items = list(params.items()) if isinstance(params, dict) else list(params or [])
        if table not in TABLES:
            return items
        out: list[tuple[str, str]] = []
        for key, value in items:
            if key == "store" and value.startswith("eq."):
                out.append(("store_id", f"eq.{self._ids(value[3:])['store_id']}"))
            else:
                out.append((key, value))
        return out

    def _row_in(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        if table not in TABLES or "store" not in row:
            return row
        new = {k: v for k, v in row.items() if k != "store"}
        if TABLES[table] not in _NO_STORE:
            new.update(self._ids(str(row["store"])))
        return new

    def _row_out(self, table: str, row: Any) -> Any:
        if table not in TABLES or not isinstance(row, dict) or "store_id" not in row:
            return row
        code = self._by_id.get(str(row["store_id"]))
        if code is None:
            for candidate in STORE_BRAND:
                if self._ids(candidate)["store_id"] == str(row["store_id"]):
                    code = candidate
                    break
        return {**row, "store": code} if code else row

    @staticmethod
    def _conflict(table: str, on_conflict: str) -> str:
        if table not in TABLES:
            return on_conflict
        return ",".join("store_id" if c.strip() == "store" else c for c in on_conflict.split(","))

    # ------------------------------------------------------------------ the calls Creative makes
    def select(
        self,
        table: str,
        params: dict[str, str] | list[tuple[str, str]] | None = None,
        *,
        count: bool = False,
        offset: int = 0,
        limit: int = 1000,
    ) -> Page:
        page = super().select(
            self._table(table), self._params(table, params), count=count, offset=offset,
            limit=limit,
        )
        return Page(rows=[self._row_out(table, r) for r in page.rows], total=page.total)

    def insert(self, table: str, row: dict[str, Any]) -> None:
        super().insert(self._table(table), self._row_in(table, row))
        _saved(table)

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        out = super().insert_returning(self._table(table), self._row_in(table, row))
        _saved(table)
        return dict(self._row_out(table, out))

    def upsert(self, table: str, rows: list[dict[str, Any]], on_conflict: str) -> None:
        super().upsert(
            self._table(table), [self._row_in(table, r) for r in rows],
            self._conflict(table, on_conflict),
        )
        _saved(table)

    def upsert_returning(
        self, table: str, rows: list[dict[str, Any]], on_conflict: str
    ) -> list[dict[str, Any]]:
        out = super().upsert_returning(
            self._table(table), [self._row_in(table, r) for r in rows],
            self._conflict(table, on_conflict),
        )
        _saved(table)
        return [self._row_out(table, r) for r in out]

    def update(self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]) -> None:
        super().update(
            self._table(table), self._params(table, filters), self._row_in(table, values)
        )
        _saved(table)

    def update_returning(
        self, table: str, filters: list[tuple[str, str]], values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        out = super().update_returning(
            self._table(table), self._params(table, filters), self._row_in(table, values)
        )
        _saved(table)
        return [self._row_out(table, r) for r in out]

    def delete_returning(self, table: str, filters: list[tuple[str, str]]) -> list[dict[str, Any]]:
        out = super().delete_returning(self._table(table), self._params(table, filters))
        _saved(table)
        return [self._row_out(table, r) for r in out]

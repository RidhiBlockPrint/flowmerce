"""Instagram > Sales: reads of the counting views (new-database-sql/instagram_sales.sql, and
instagram_sales_links.sql for the orders our own links brought).

Only grouped rows are read, never orders: the conditions of sales.candidate_filters keep the rows
that may be Instagram (plus each day's every-order row for the share), so a 90-day page reads about
1,600 small rows for both brands (measured 18 Dec 2026). Reads go 1,000 rows at a time, the
database's own page size, and stop at MAX_READS; reaching it is logged, never hidden.
"""

from __future__ import annotations

import logging
from datetime import date
from typing import Any, Final

from ..shipping.supabase import SupabaseClient
from . import sales, sales_links
from .config import instagram_client

log = logging.getLogger(__name__)

VISITS: Final = "ig_visit_daily"
PAGES: Final = "ig_visit_pages"
LINKS: Final = "ig_visit_links"
LINK_TAGS: Final = "utm_source,utm_medium,utm_campaign,utm_content"
MARKS: Final = "is_test,cancelled,fully_refunded,currency,orders,total,refunded"
WHERE_FROM: Final = "referrer_host,utm_source,utm_medium,source_name"
# Every grouping column, so the order is total and paging never repeats or skips a row.
GROUPED_BY: Final = f"{WHERE_FROM},is_test,cancelled,fully_refunded,currency"
READ_SIZE: Final = 1000
MAX_READS: Final = 6


def visits(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The stores' Instagram-looking visit rows and each day's all-orders row, `first` to `last`."""
    conditions = ["kind.eq.all", *sales.candidate_filters()]
    columns = f"store_id,day,kind,{WHERE_FROM},{MARKS}"
    order = f"store_id,day,kind,{GROUPED_BY}"
    return _read(VISITS, _params(columns, store_ids, (first, last), conditions, order), c)


def pages(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The stores' Instagram-looking visit rows by the page they first opened, `first` to `last`."""
    columns = f"store_id,day,landing_path,{WHERE_FROM},{MARKS}"
    order = f"store_id,day,landing_path,{GROUPED_BY}"
    conditions = sales.candidate_filters()
    return _read(PAGES, _params(columns, store_ids, (first, last), conditions, order), c)


def links(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The stores' orders whose first visit came through our own Instagram links, by campaign and
    content tag, `first` to `last` (only those are in the view; see sales_links.is_own_link)."""
    columns = f"store_id,day,{LINK_TAGS},{MARKS}"
    order = f"store_id,day,{LINK_TAGS},is_test,cancelled,fully_refunded,currency"
    conditions = [f"utm_source.eq.{sales_links.OWN_SOURCE}"]
    return _read(LINKS, _params(columns, store_ids, (first, last), conditions, order), c)


def _params(
    columns: str,
    store_ids: list[str],
    days: tuple[date, date],
    conditions: list[str],
    order: str,
) -> list[tuple[str, str]]:
    first, last = days
    return [
        ("select", columns),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("day", f"gte.{first.isoformat()}"),
        ("day", f"lte.{last.isoformat()}"),
        ("or", f"({','.join(conditions)})"),
        ("order", order),
    ]


def _read(
    view: str, params: list[tuple[str, str]], c: SupabaseClient | None
) -> list[dict[str, Any]]:
    client = c or instagram_client()
    rows: list[dict[str, Any]] = []
    for n in range(MAX_READS):
        got = client.select(view, params, offset=n * READ_SIZE, limit=READ_SIZE).rows
        rows.extend(got)
        if len(got) < READ_SIZE:
            return rows
    # Rows come sorted by store, then day: past the cap the last store's later days are left out.
    log.warning(
        "Instagram sales: %s reached %d rows; the last store's later days are left out.",
        view,
        len(rows),
    )
    return rows

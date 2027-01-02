"""What to collect for a shoot: the post's props and products, each with its India stock (owner,
29 Dec 2026: "which items in inventory are there for photoshoot"; then "Use India stock";
docs/plans/instagram-work-page.md). Shown on Work and, when asked for, on Shoot days.

A post's shot plan may use more products than the team chose, so while the plan counts (the rule of
shoot_days.py) its products and props are listed too.

The stock comes from the read-only view flowmerce.ig_prop_stock
(new-database-sql/instagram_prop_stock.sql) over the ERP's India stock, a copy made on 14 Nov 2026:
its date is always said, and it does not tell whether an item is in the studio. One figure a
product, its sizes added up. Sizes that are not in the copy are said to be missing, never counted
as none.

Errors: a post that cannot be read fails loudly, as the rest of the page does. Stock that cannot be
read is quiet and logged: the props are listed and say so.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any, Final
from zoneinfo import ZoneInfo

from ..shipping.supabase import SupabaseError
from . import data, service, shoot_days, work_tasks
from .config import TEAM_TIMEZONE, content_engine_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
Stock = Mapping[tuple[str, str], Row]
SQL_FILE: Final = "instagram_prop_stock.sql"
NOT_CONNECTED: Final = "India stock is not connected yet"
NOT_READ: Final = "India stock could not be read"
NOT_FOUND: Final = "Not found in India stock"


# ------------------------------------------------------------------------------------------ pages
def with_props(page: Row) -> Row:
    """The Work page, its props tasks and due shoots each with what to collect. Today's own answer
    (INSTAGRAM_WORK_PAGE off) comes back as it is."""
    if "kinds" not in page:
        return page
    today = date.fromisoformat(page["today"])
    groups: dict[str, list[Row]] = page["groups"]
    need = {
        t["post_id"] for some in groups.values() for t in some if work_tasks.shows_props(t, today)
    }
    lists = _lists_for(data.posts_to_film(sorted(need), _post_reads()))
    listed = {
        name: [
            {**t, "props": lists.get(t["post_id"])} if work_tasks.shows_props(t, today) else t
            for t in some
        ]
        for name, some in groups.items()
    }
    return {**page, "groups": listed}


def day_page(brand: str, day_text: str) -> Row:
    """One shoot day's props and stock, asked for from Shoot days: one list a post to film."""
    day = service._day(day_text, "shoot day")
    ids = [s["id"] for s in service._stores(brand)]
    reads = _post_reads()
    found = data.open_steps(ids, day, (work_tasks.SHOOT,), since=day, post_extra=reads).rows
    lists = _lists_for([r["post"] for r in found])
    return {
        "day": day.isoformat(),
        "posts": [
            {"post_id": r["post_id"], "title": r["post"]["title"], "props": lists[r["post_id"]]}
            for r in found
        ],
    }


def _post_reads() -> str:
    """A post's props; its shot plan too while Flowmerce writes them."""
    return data.POST_SHOT_PLAN if content_engine_on() else "props"


# -------------------------------------------------------------------------------- what to collect
def _lists_for(posts: list[Row]) -> dict[str, Row]:
    """What to collect for each of these posts, by the post's id; the stock is read once for all."""
    products = {str(p["id"]): _products_of(p) for p in posts}
    stores = sorted({str(p["store_id"]) for p in posts})
    stock, unread = _read_stock(stores, {str(x["id"]) for some in products.values() for x in some})
    return {
        str(p["id"]): {
            "words": _props_of(p),
            "products": [
                {
                    "title": x["title"],
                    "stock": unread or in_words(stock.get((str(p["store_id"]), str(x["id"])))),
                }
                for x in products[str(p["id"])]
            ],
        }
        for p in posts
    }


def _products_of(post: Row) -> list[Row]:
    """The team's products, then those its shot plan adds, each once. Two products may share a
    title, so only their ids tell them apart; one the plan names without an id goes by its title."""
    plan = _plan_of(post)
    added = [x for row in plan["rows"] for x in row["products"]] if plan else []
    every = [*(post.get("products") or []), *added]
    by_id = {x["id"]: x for x in every if x["id"]}
    titles = {x["title"] for x in by_id.values()}
    no_id = {x["title"]: x for x in every if not x["id"] and x["title"] not in titles}
    return [*by_id.values(), *no_id.values()]


def _props_of(post: Row) -> str:
    plan = _plan_of(post)
    words = plan["before"].get("props") if plan else post.get("props")
    return str(words or "").strip()


def _plan_of(post: Row) -> Row | None:
    """The post's shot plan while it is the master copy, as Shoot days reads it."""
    written: Row | None = post.get("written")
    return written["plan"] if written and shoot_days._plan_counts(post, written) else None


# ------------------------------------------------------------------------------------- the stock
def _read_stock(stores: Iterable[str], handles: Iterable[str]) -> tuple[Stock, str]:
    """The stock of these products, and what to say when it could not be read."""
    handles = sorted(h for h in handles if h)
    if not handles:
        return {}, ""
    try:
        rows = data.prop_stock([*stores], handles)
    except SupabaseError as e:
        if e.state == "schema_missing":
            log.warning("Instagram: %s is not run yet; props show without stock.", SQL_FILE)
            return {}, NOT_CONNECTED
        log.warning("Instagram: India stock could not be read (%s)", e.state)
        return {}, NOT_READ
    return {(str(r["store_id"]), str(r["handle"])): r for r in rows}, ""


def in_words(row: Mapping[str, Any] | None) -> str:
    """A product's stock as the page says it: always with the day it was counted, and with how many
    of its sizes the figure covers when some are not in the copy."""
    if row is None or not row["sizes_found"] or row["units_for_sale"] is None:
        return NOT_FOUND
    left, found, sizes = int(row["units_for_sale"]), int(row["sizes_found"]), int(row["sizes"])
    count = f"{left} in India" if left > 0 else "None in India"
    counted = f"as of {_day(row['as_of'])}" if row["as_of"] else "date not known"
    if found < sizes:
        return (
            f"{count} for {found} of {sizes} sizes ({counted}); "
            "the other sizes are not in the stock list"
        )
    return f"{count}, all sizes together ({counted})" if sizes > 1 else f"{count} ({counted})"


def _day(moment: str) -> str:
    day = datetime.fromisoformat(moment).astimezone(ZoneInfo(TEAM_TIMEZONE))
    return f"{day.day} {day:%b %Y}"

"""Instagram > Sales: the orders our own Instagram links brought, by post format and by link (owner,
21 Dec 2026: "Build it now"; docs/plans/instagram-look.md, phase D, "Sales from our own links").

The database only counts (view ig_visit_links, new-database-sql/instagram_sales_links.sql: orders
grouped by store, the store's day and the campaign and content tags of the buyer's first visit). The
rules live here, as plain functions with offline tests:
- An order counts when its first visit came through one of OUR links: Flowmerce's tracked links
  write utm_source=instagram and utm_medium=social (lib/instagramSales.js, trackedLink). A post's
  link carries the post's short name as the campaign and its format as the content; the bio, story
  and own-word links carry a campaign and no format.
- Test, cancelled and fully refunded orders do not count; net sales as on the rest of Sales
  (sales.counts, sales.net_cents).
- Tags are shown only as small letters, digits and dashes, at most TAG_LIMIT long, so whatever a
  link was typed with never reaches the page as anything else.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from typing import Any, Final

from . import sales

OWN_SOURCE: Final = "instagram"
OWN_MEDIUM: Final = "social"
TOP_LINKS: Final = 5
TAG_LIMIT: Final = 40
NO_FORMAT: Final = ""  # bio, story and own-word links: no post, so no format


def is_own_link(row: Mapping[str, Any]) -> bool:
    """The first visit came through one of our own tracked Instagram links."""
    return row.get("utm_source") == OWN_SOURCE and row.get("utm_medium") == OWN_MEDIUM


def tag(value: Any) -> str:
    """A link tag as the page may show it: small letters, digits and single dashes, at most
    TAG_LIMIT long, as the tracked links write them; '' when nothing is left."""
    word = re.sub(r"[^a-z0-9]+", "-", str(value or "").lower()).strip("-")
    return word[:TAG_LIMIT].rstrip("-")


def counted_links(
    rows: Iterable[Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """The rows that count, each {campaign, format, orders, net_cents}; and (store id, day) of each
    row left out because an amount could not be read, for the log."""
    out: list[dict[str, Any]] = []
    unreadable: list[tuple[str, str]] = []
    for r in rows:
        if not is_own_link(r) or not sales.counts(r):
            continue
        net = sales.net_cents(r)
        if net is None:
            unreadable.append((str(r["store_id"]), str(r["day"])[:10]))
            continue
        out.append(
            {
                "campaign": tag(r.get("utm_campaign")),
                "format": tag(r.get("utm_content")),
                "orders": int(r.get("orders") or 0),
                "net_cents": net,
            }
        )
    return out, unreadable


def by_format(counted: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Orders and net sales per post format ({format, orders, net_cents}; format NO_FORMAT for the
    bio, story and own-word links), most orders first; ties go to the higher net sales, then the
    format."""
    return _ranked(_summed_by(counted, ("format",)))


def top_links(counted: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The TOP_LINKS links that brought the most orders: {campaign, format, orders, net_cents}."""
    return _ranked(_summed_by(counted, ("campaign", "format")))[:TOP_LINKS]


def _summed_by(
    counted: Iterable[Mapping[str, Any]], keys: tuple[str, ...]
) -> list[dict[str, Any]]:
    groups: dict[tuple[str, ...], dict[str, Any]] = {}
    for r in counted:
        key = tuple(str(r[k]) for k in keys)
        named = dict(zip(keys, key, strict=True))
        hit = groups.setdefault(key, {**named, "orders": 0, "net_cents": 0})
        hit["orders"] += int(r["orders"])
        hit["net_cents"] += int(r["net_cents"])
    return list(groups.values())


def _ranked(groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(
        groups,
        key=lambda g: (-g["orders"], -g["net_cents"], g.get("format", ""), g.get("campaign", "")),
    )

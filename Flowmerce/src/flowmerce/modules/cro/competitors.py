"""The competitor list (owner, 10 Dec 2026; docs/plans/competitors.md): the brands the team follows,
one list for CRO > Competitors (speed) and Creative Strategist > Competitor ads.

The list starts with the 90 brands of the "Competitor creative playbook V2" in its five groups
(new-database-sql/competitors.sql). The team adds websites, marks direct competitors, says which of
our brands each one competes with and ticks the few to compare on speed, in the Competitors tab's
Edit list. Nothing is deleted: "Stop tracking" sets `active` off, so logged ads keep their brand.

Error strategy: a value that cannot be used fails loudly (CompetitorError, naming the brand and what
to do); a database failure is raised as SupabaseError for the route to explain. Nothing falls back
quietly here.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Final
from urllib.parse import urlsplit

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import data

TABLE: Final = "competitor"
FIELDS: Final = (
    "id,name,playbook_group,kind,competes_with,website,specialty,compare_speed,active,updated_by,"
    "updated_at"
)
# The playbook's five groups, in its own order.
GROUPS: Final[dict[str, str]] = {
    "performance_d2c": "D2C performance brands",
    "home_textile": "Home textile & bedding",
    "home_lifestyle": "Home & lifestyle D2C",
    "premium_retail": "Premium home retailers",
    "block_print": "Block print & table linen",
}
KINDS: Final = ("direct", "inspiration")
COMPETES: Final = ("ridhi", "cpc", "both")
MAX_NAME: Final = 100
MAX_SPECIALTY: Final = 200
MAX_LISTED: Final = 500  # far above the playbook's 90; the list is read whole for the Edit drawer
OWNER_STORE: Final = "RBP"  # the list belongs to the workspace; Ridhi's store row names it
_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+")
_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class CompetitorError(ValueError):
    """A competitor value that cannot be used; the message names the brand and says what to do."""


def competitor_list(c: SupabaseClient) -> list[dict[str, Any]]:
    """Every brand on the list, by playbook group then name. Raises SupabaseError."""
    params = [("select", FIELDS), ("order", "playbook_group.asc,name.asc")]
    return list(c.select(TABLE, params, limit=MAX_LISTED).rows)


def add(body: dict[str, Any], who: str, c: SupabaseClient, now: datetime) -> dict[str, Any]:
    """Put a new brand on the list (name and group required). A name already on the list is
    refused with that name, so pressing Save twice keeps one row."""
    row = new_competitor(body)
    row.update(
        workspace_id=str(data.store_row(OWNER_STORE, c)["workspace_id"]),
        updated_by=who,
        updated_at=now.astimezone(UTC).isoformat(),
    )
    try:
        return c.insert_returning(TABLE, row)
    except SupabaseError as e:
        if e.state == "conflict":
            raise CompetitorError(f"{row['name']} is already on the list: edit that one.") from None
        raise


def change(
    competitor_id: str, body: dict[str, Any], who: str, c: SupabaseClient, now: datetime
) -> dict[str, Any]:
    """Change the given fields of one brand. Raises SupabaseError 'not_found' for an unknown id."""
    if not _ID.fullmatch(competitor_id):
        raise SupabaseError("not_found", f"No competitor with id {competitor_id!r}.")
    values = changes(body)
    if not values:
        raise CompetitorError("Nothing to change: give a name, group, website or another field.")
    values.update(updated_by=who, updated_at=now.astimezone(UTC).isoformat())
    try:
        rows = c.update_returning(TABLE, [("id", f"eq.{competitor_id}")], values)
    except SupabaseError as e:
        if e.state == "conflict":
            raise CompetitorError(f"{values.get('name')} is already on the list.") from None
        raise
    if not rows:
        raise SupabaseError("not_found", f"No competitor with id {competitor_id}.")
    return rows[0]


def new_competitor(body: dict[str, Any]) -> dict[str, Any]:
    """The checked columns of a new brand: a name and a group are required."""
    row = changes(body)
    if "name" not in row:
        raise CompetitorError("Give the brand's name.")
    if "playbook_group" not in row:
        raise CompetitorError(f"Choose the group {row['name']} belongs to.")
    return row


def changes(body: dict[str, Any]) -> dict[str, Any]:
    """The checked columns among the given fields; fields not given are left out."""
    out: dict[str, Any] = {}
    if "name" in body:
        out["name"] = _name(body["name"])
    label = out.get("name") or "This brand"
    if "playbook_group" in body:
        out["playbook_group"] = _one_of(body["playbook_group"], tuple(GROUPS), label, "group")
    if "kind" in body:
        out["kind"] = _one_of(body["kind"], KINDS, label, "kind")
    if "competes_with" in body:
        out["competes_with"] = _one_of(body["competes_with"], COMPETES, label, "brand")
    if "website" in body:
        out["website"] = origin_of(str(body["website"] or ""), label)
    if "specialty" in body:
        out["specialty"] = _text(body["specialty"], MAX_SPECIALTY, label, "specialty")
    for flag in ("compare_speed", "active"):
        if flag in body:
            out[flag] = _yes_no(body[flag], label, flag)
    return out


def origin_of(raw: str, label: str = "This brand") -> str | None:
    """A website as CrUX knows it: 'www.example.com/shop' -> 'https://www.example.com'. Empty ->
    None. Anything that is not a plain web address is refused, naming the brand."""
    text = raw.strip().lower()
    if not text:
        return None
    parts = urlsplit(text if "://" in text else f"https://{text}")
    host = parts.hostname or ""
    if parts.scheme not in ("http", "https") or not _HOST.fullmatch(host):
        raise CompetitorError(
            f"{label}: '{raw.strip()[:80]}' is not a website. Give it like www.example.com."
        )
    return f"https://{host}"


def for_brand(rows: list[dict[str, Any]], brand: str) -> list[dict[str, Any]]:
    """The brands that compete with `brand` ('ridhi', 'cpc'); 'all' keeps every one."""
    if brand == "all":
        return list(rows)
    return [r for r in rows if r.get("competes_with") in (brand, "both")]


def compared_on_speed(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Active brands ticked "compare speed"."""
    return [r for r in rows if r.get("active") and r.get("compare_speed")]


def _name(value: Any) -> str:
    name = " ".join(str(value or "").split())
    if not 1 <= len(name) <= MAX_NAME:
        raise CompetitorError(f"Give the brand's name (1-{MAX_NAME} characters).")
    return name


def _one_of(value: Any, allowed: tuple[str, ...], label: str, what: str) -> str:
    text = str(value or "").strip()
    if text not in allowed:
        raise CompetitorError(f"{label}: choose a {what} from: {', '.join(allowed)}.")
    return text


def _yes_no(value: Any, label: str, what: str) -> bool:
    # bool("false") is True: only real true/false is accepted, so text never flips a tick.
    if not isinstance(value, bool):
        raise CompetitorError(f"{label}: {what} must be true or false.")
    return value


def _text(value: Any, most: int, label: str, what: str) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > most:
        raise CompetitorError(f"{label}: the {what} is too long (at most {most} characters).")
    return text

"""A creator's private address link (owner, 22 Dec 2026, L2; plan:
docs/plans/instagram-gift-go-live.md 2.2 and 4.4, part 2). The team makes a link for a gift round;
the creator fills in their own address once, without signing in, and it fills the gift form.

A round has at most one link: a new one replaces it, and any address already received (the page asks
first). The link's secret is 32 random bytes; only its SHA-256 is stored, so nobody can rebuild a
link from the database. A link works once, for LINK_DAYS, and only while the round can get a gift.
Every bad link (wrong, used, expired, replaced, round ended) is one LinkClosedError, so the public
page never tells which. The address is encrypted before it is stored (gift_hold.py) and deleted
when Amazon has the gift, on Forget, on a new link, or KEEP_DAYS after it came in.

Errors. Loud to the team: a link that could not be made. Loud to the creator: a field that is not
right (naming the field, never repeating what was typed). Quiet with a log line: the round's history
line, and the received address when it cannot be read (the form is then filled in by hand). No log
line, history line or exception here holds a secret or an address.
"""

from __future__ import annotations

import hashlib
import logging
import re
import secrets
from datetime import datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import data, gift_hold, gifts, service
from . import gift_data as gdata
from . import gift_service as gs
from .config import gift_address_link_on
from .service import InputError

log = logging.getLogger(__name__)

LINK_DAYS: Final = 14
# The creator's page promises "within 30 days" and the clean-up runs once a day, so it takes an
# address a day early.
KEEP_DAYS: Final = gifts.HOLD_DAYS - 1
SECRET_BYTES: Final = 32
SECRET: Final = re.compile(r"[A-Za-z0-9_-]{43}")  # 32 bytes as token_urlsafe writes them
BRAND_NAME: Final = {"ridhi": "Ridhi Block Print", "cpc": "Cotton Print Club"}
BY_CREATOR: Final = "the creator"


class LinkClosedError(Exception):
    """This link does not work (any more); never says why."""


# ------------------------------------------------------------------------------------- the team
def make_link(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """A new link for the round, replacing an earlier one. `secret` is given this once only. An
    address already received is replaced only when the person said so (`replace_received`)."""
    if not gift_address_link_on():
        raise InputError("Address links are switched off (INSTAGRAM_GIFT_ADDRESS_LINK).")
    gift_hold.check_key()
    collab = gs.round_for_gift(body.get("collab_id"))
    secret = secrets.token_urlsafe(SECRET_BYTES)
    row = {
        "collab_id": collab["id"],
        "fingerprint": _fingerprint(secret),
        "expires_at": (now + timedelta(days=LINK_DAYS)).isoformat(),
        "used_at": None,
        "secret": None,
        "created_by": by,
        "created_at": now.isoformat(),
    }
    gdata.drop_address_link(collab["id"], received_too=body.get("replace_received") is True)
    try:
        gdata.insert_address_link(row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        raise InputError(
            f"{gs.who(collab)}: the address has just arrived, or someone else made a link. Reload."
        ) from None
    _history(collab, "made", by)
    return {"secret": secret, "round": gs.who(collab), "address_link": _view(row, now)}


def link_view(collab_id: str, now: datetime) -> dict[str, Any] | None:
    """What the round shows about its link: none, waiting, expired or received, with its date;
    no_table before the SQL file is run. None while links are switched off or cannot be read."""
    return _view_and_secret(collab_id, now)[0]


def received_for(collab_id: str, now: datetime) -> dict[str, Any] | None:
    """The link's state with the received address, for the gift form of a person who may send."""
    view, secret = _view_and_secret(collab_id, now)
    if view is None or not secret:
        return view
    try:
        return {**view, "address": gift_hold.unseal(secret, now)["address"]}
    except (gift_hold.UnreadableError, InputError) as e:  # too old or another key; or no key at all
        log.warning(
            "Instagram gifts: round %s's received address was not read (%s).",
            collab_id,
            type(e).__name__,
        )
        return {**view, "state": "unreadable"}


def _view_and_secret(collab_id: str, now: datetime) -> tuple[dict[str, Any] | None, str]:
    if not gift_address_link_on():
        return None, ""
    try:
        row = gdata.address_link(collab_id) or {}
    except SupabaseError as e:
        log.warning("Instagram gifts: an address link was not read (%s).", e.state)
        return ({"state": "no_table"} if gdata.not_set_up(e) else None), ""
    return _view(row, now), str(row.get("secret") or "")


def _view(row: dict[str, Any], now: datetime) -> dict[str, Any]:
    if not row:
        return {"state": "none"}
    if row["used_at"]:
        return {"state": "received", "at": row["used_at"]}
    return {"state": "expired" if _run_out(row, now) else "waiting", "at": row["expires_at"]}


# ---------------------------------------------------------------------------------- the creator
def brand_of_link(secret: Any, now: datetime) -> str:
    """The brand's name for an open link; LinkClosedError for any other."""
    return BRAND_NAME[service._brand_of(_open_round(secret, now)["store_id"])]


def receive(secret: Any, address: Any, now: datetime) -> None:
    """Keep the creator's address, once: the check that the link is still open and the save are one
    database step, so of two sends one is kept."""
    collab = _open_round(secret, now)
    sealed = gift_hold.seal({"address": gifts.clean_address(address)}, now)
    if not gdata.fill_address_link(_fingerprint(secret), sealed, now.isoformat()):
        raise LinkClosedError
    _history(collab, "received", BY_CREATOR)


def _open_round(secret: Any, now: datetime) -> dict[str, Any]:
    if not isinstance(secret, str) or not SECRET.fullmatch(secret):
        raise LinkClosedError
    row = gdata.address_link_by(_fingerprint(secret))
    if row is None or row["used_at"] or _run_out(row, now):
        raise LinkClosedError
    collab = gdata.collab_for_gift(row["collab_id"])
    if collab is None or gifts.why_no_gift(collab):
        raise LinkClosedError
    return collab


def _run_out(row: dict[str, Any], now: datetime) -> bool:
    return now >= datetime.fromisoformat(str(row["expires_at"]))


def _fingerprint(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# ------------------------------------------------------------------------------------- deleting
def forget(collab_ids: list[str]) -> None:
    """Forget a creator: their links and addresses go. Without the table there is nothing to do."""
    try:
        gdata.drop_address_links(collab_ids)
    except SupabaseError as e:
        if not gdata.not_set_up(e):
            raise


def clean(now: datetime) -> int:
    """Delete unused links that ran out, addresses past KEEP_DAYS, and any whose gift Amazon already
    has; how many. Needs no Amazon and no switch."""
    old = (now - timedelta(days=KEEP_DAYS)).isoformat()
    gone = gdata.drop_old_address_links(now.isoformat(), old)
    made = {r["collab_id"]: r["created_at"] for r in gdata.address_links()}
    done = {
        o["collab_id"]
        for o in gdata.live_orders_of_rounds(list(made))
        if o["state"] in gifts.AT_AMAZON and _before(made[o["collab_id"]], o["posted_at"])
    }
    gdata.drop_address_links(sorted(done))
    return gone + len(done)


def _before(made: Any, posted: Any) -> bool:
    return datetime.fromisoformat(str(made)) < datetime.fromisoformat(str(posted))


def _history(collab: dict[str, Any], what: str, by: str) -> None:
    try:
        data.add_history(collab["workspace_id"], "collab", collab["id"], {"address_link": what}, by)
    except SupabaseError as e:
        log.warning("Instagram gifts: an address link's history was not written (%s).", e.state)

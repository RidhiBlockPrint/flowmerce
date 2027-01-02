"""Creative Strategist > Video briefs and Static briefs: the page answers, saving and drafting.

Owner, 9 Dec 2026 (Phase 2 of the media buyer's sheets). The brief rows come from
`version_briefs.py` (free rules over the live ad figures); the team's status, owner, due date, note
and words per row are kept in flowmerce.creative_version (new-database-sql/creative_versions.sql).
Claude drafts the exact words of one winner when a person presses "Draft words"
(`version_words.py`); a person edits and approves each row's words.

Error strategy:
- loudly to the person: a save or approval that cannot be stored (the message names the version
  and, when the table is missing, the SQL file to run); an approval of words that changed since the
  page opened; with the claims guard on (ADS_CLAIMS_GUARD, 17 Dec 2026), an approval of words that
  make an unconfirmed claim or name a sale that is over (the message names each problem);
  drafting when saving is not ready, when the brand's weekly brief cap ($3) or the
  shared Claude limit is used up, or when Claude fails;
- quietly, with a log line: reading the saved rows (a missing table or a database that does not
  answer leaves every row "To do" with no words, and the page says why saving is paused), and the
  history line after a stored save (the save itself stands);
- the log only: each Claude call's cost (claude_usage) and the drafted versions' ids.

Words: a row's `words_by` says who writes them. "rule" rows carry Flowmerce's own fixed words
(print to use, where to cut) and are never saved over. "claude" rows start empty; Claude fills only
rows with no words at all, so a person's typed draft or an earlier draft is never replaced.
Nothing is ever written to Meta.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Collection
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..ads import claims_guard
from ..ads.config import claims_guard_on
from ..ads.metrics import stale_offer_reasons
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    agent_budget,
    brief_winners,
    creative_groups,
    newdb,
    products,
    version_briefs,
    version_words,
)
from .config import in_dollars_on, store_for, version_briefs_on
from .service import InputError

log = logging.getLogger(__name__)

STATUSES = ("todo", "in_progress", "done", "uploaded")
FIELDS = ("status", "owner", "due_date", "note", "words")
OWNER_MAX, NOTE_MAX, WORDS_MAX = 100, 2000, 4000
ITEM_ID = re.compile(r"^(video|static):[A-Za-z0-9/_-]{1,80}$")
PERIOD_DAYS = 30
SAVING_NOTES = {
    "missing": "Every winner and version below is live, but status, words and approvals cannot be "
    "saved (and no words drafted) until new-database-sql/creative_versions.sql is run in Supabase.",
    "unreachable": "The team's saved rows could not be read from the database just now, so saving "
    "and drafting are paused: reload the page in a few minutes.",
}
OFF_NOTE = (
    "Video and Static briefs are switched off. They come on with CREATIVE_VERSION_BRIEFS=on in the "
    "server settings."
)


class NotReadyError(Exception):
    """Saving or drafting cannot work yet; the message says what to do."""


# ------------------------------------------------------------------ the page
def briefs(brand: str, kind: str, today: date | None = None) -> dict[str, Any]:
    """One brief sheet (video or static): every winner with its rows, merged with what the team
    saved. Read-only; one answer per page opening."""
    _check_kind(kind)
    if not version_briefs_on():
        return {"brand": brand, "kind": kind, "enabled": False, "note": OFF_NOTE}
    today = today or _today(brand)
    sheet = _sheet(brand, kind, today)
    confirmed = _confirmed_claims(brand)
    offer = _live_offer_quietly(brand) or ""
    ids = [r["item_id"] for b in sheet["winners"] for r in b["rows"]]
    saved, state = _saved_quietly(brand, ids)
    for block in sheet["winners"]:
        block["confirmed_claims"] = sorted(confirmed)
        block["claims_live_offer"] = offer
        for row in block["rows"]:
            _merge(row, saved.get(row["item_id"]), block, today)
        words = f"{block.get('headline') or ''}\n{block.get('primary_text') or ''}"
        block["warnings"] = stale_offer_reasons(words, today, 100)
        block["drafting"] = any(_needs_words(r) for r in block["rows"]) and (
            kind == version_briefs.VIDEO or bool(block.get("live_offer"))
        )
    return {
        "brand": brand,
        "kind": kind,
        "enabled": True,
        "as_of": today.isoformat(),
        "saving_ready": state == "ready",
        "saving_note": SAVING_NOTES.get(state),
        "claude_ready": claude.configured(),
        "inr_rate": None if in_dollars_on() else _rupees(today),  # dollars only (11 Dec 2026)
        "cap": {
            "week_usd": round(agent_budget.spent((version_words.WORDS_KIND,), brand), 2),
            "limit_usd": version_words.weekly_cap(today),
        },
        **sheet,
        "rules_note": "Claims allowed: "
        + "; ".join(claims_guard.allowed_lines(confirmed))
        + ". No order-by dates, Christmas delivery promises, reviews or unconfirmed claims.",
    }


def _today(brand: str) -> date:
    """The ad account's own date (its time zone), as the Ads pages use it."""
    from ..ads import service as ads_service

    return date.fromisoformat(str(ads_service.settings(brand)["today"]))


def _rupees(today: date) -> float | None:
    """Rupees for one US dollar (Ads' rule; None when unknown), for "$ (₹)" figures."""
    from ..ads import service as ads_service

    return ads_service.rupees_per_dollar(today)


def _needs_words(row: dict[str, Any]) -> bool:
    """A row Claude may fill: Claude writes its words, and it has none yet."""
    return bool(row["words_by"] == "claude" and not row["words"])


def _check_kind(kind: str) -> None:
    if kind not in version_briefs.KINDS:
        raise InputError(f"kind must be one of {', '.join(version_briefs.KINDS)}.")


def _sheet(brand: str, kind: str, today: date) -> dict[str, Any]:
    """The rule-built sheet from the live ad figures (the Ads answers are kept 5 minutes)."""
    ads, extras, context = _facts(brand, today)
    picked = _picked_quietly(brand, kind)
    return version_briefs.build(kind, ads, extras, context | {"picked": picked})


def _facts(
    brand: str, today: date
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], dict[str, Any]]:
    """What both kinds' sheets are built from: the ads, Creative's facts per ad and the rest of
    version_briefs.build's context, without the hand picks. Read side by side."""
    from ..ads import service as ads_service
    from . import service

    frm = (today - timedelta(days=PERIOD_DAYS)).isoformat()
    found, where, every, offer = service._side_by_side(
        lambda: ads_service.creatives(brand, frm, None),
        lambda: ads_service.launch_map(brand),
        lambda: ads_service.every_ad_lifetime(brand),
        lambda: _live_offer_quietly(brand),
    )
    ads = found["ads"]
    launch: dict[str, dict[str, Any]] = {}
    for x in where["launch"]:
        launch.setdefault(x["product_line"], x)
    context = {
        "win_roas": where["win_roas"],
        "stamp": today.strftime("%d-%b-%y"),
        "launch": launch,
        "every_ad": every["ads"],
        "links": every["links"],
        "account_id": every["account_id"],
        "live_offer": offer,
    }
    return ads, _extras(brand, ads, today), context


# ------------------------------------------------------------------ for the To make board
def winners_to_version(brand: str) -> list[dict[str, Any]]:
    """Every winner of both kinds with its versions, for the board's suggestions (cards.py). Kept
    like an Ads answer; callers must not change it."""
    from ..ads import data as ads_data

    today = _today(brand)
    return ads_data.answer(
        ("winners_to_version", brand, today, newdb.judging_saves()),
        lambda: _blocks(brand, today, None),
    )


def blocks_of(brand: str, ad_id: str) -> list[dict[str, Any]]:
    """What can be made from one ad, whether or not it is on the briefs today: its own kind's
    versions, and the one the other kind makes from it. Empty for a catalogue ad."""
    if not re.fullmatch(r"\d{1,30}", ad_id):
        raise InputError(f"Unknown ad {ad_id!r}: reload the page.")
    return [b for b in _blocks(brand, _today(brand), {ad_id}) if b["ad_id"] == ad_id]


def blocks_to_fix(brand: str, ad_ids: Collection[str]) -> dict[str, dict[str, Any]]:
    """What the ads' own kind can make from each of them, by ad (creative/diagnosis.py says which
    are worth fixing). A catalogue ad has none."""
    if not ad_ids:
        return {}
    wanted = set(ad_ids)
    found = _blocks(brand, _today(brand), wanted)
    return {b["ad_id"]: b for b in found if b["ad_id"] in wanted and not b.get("cross")}


def one_version(brand: str, item_id: str, ad_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """One version of an ad: the winner's block and the row, with what the team saved for it."""
    for block in blocks_of(brand, ad_id):
        for row in block["rows"]:
            if row["item_id"] == item_id:
                found, _state = _saved_quietly(brand, [item_id])
                saved = found.get(item_id)
                if saved and not _saved_for(brand, item_id, ad_id):
                    saved = None
                _merge(row, saved, block, _today(brand))
                return block, row
    raise InputError("That version cannot be made from this ad any more: reload the page.")


def _saved_for(brand: str, item_id: str, ad_id: str) -> bool:
    """Whether what the team saved for this version is about this ad. It is kept by code only, and
    two ads can share a code (CR13), so words written for one video must not start the card of
    another (reviewer, 22 Dec 2026). It is this ad's when every ad of the code is a copy of it, or
    when the brief page makes the version from it or a copy."""
    kind, version = item_id.split(":", 1)
    code = version.rsplit("-", 1)[0].upper()
    copies = _copies(ad_id, _creatives(brand))
    context = _facts(brand, _today(brand))[2]
    same_code = {a["id"] for a in context["every_ad"] if str(a.get("code") or "").upper() == code}
    if same_code <= copies:
        return True
    return any(
        block["ad_id"] in copies and any(r["item_id"] == item_id for r in block["rows"])
        for block in _sheet(brand, kind, _today(brand))["winners"]
    )


def _creatives(brand: str) -> dict[str, str]:
    """The creative each of the store's ads is a copy of, as Winners counts copies."""
    from . import service, tagging

    return service._alone_when_nameless(
        creative_groups.creative_by_store_ad(tagging.store_ads(brand))
    )


def _copies(ad_id: str, creatives: dict[str, str]) -> set[str]:
    """The ids of an ad and its copies; an ad the store list does not have stands alone."""
    return set(creative_groups.copies_of(ad_id, creatives)) if ad_id in creatives else {ad_id}


def _blocks(brand: str, today: date, chosen: set[str] | None) -> list[dict[str, Any]]:
    """The winner blocks of both kinds (`chosen`: with those ads among them; else a code shows its
    ad that won), without live offer versions (type "christmas"; owner, 22 Dec 2026), each with
    whether its ad won, its picture, product and the live offer."""
    from . import tagging

    ads, extras, context = _facts(brand, today)
    pictures = tagging.store_ads(brand)
    creatives = _creatives(brand)
    every, win_roas = context["every_ad"], context["win_roas"]

    def won(ad: str) -> bool:
        return brief_winners.has_won(_copies(ad, creatives), every, ads, win_roas)

    out = []
    for kind in version_briefs.KINDS:
        picked = chosen or _picked_quietly(brand, kind)
        if not chosen:
            picked = picked | brief_winners.winners_not_shown(every, win_roas, picked, won)
        for block in version_briefs.build(kind, ads, extras, context | {"picked": picked})[
            "winners"
        ]:
            rows = [r for r in block["rows"] if r["type"] != "christmas"]
            if not rows:
                continue
            ad = block["ad_id"]
            out.append(
                block
                | {
                    "rows": rows,
                    "won": won(ad),
                    "picture": (pictures.get(ad) or {}).get("thumbnail_url"),
                    "product_handle": extras.get(ad, {}).get("product_handle"),
                    "live_offer": context["live_offer"],
                    "confirmed_claims": sorted(_confirmed_claims(brand)),
                    "claims_live_offer": context["live_offer"] or "",
                }
            )
    return out


def _confirmed_claims(brand: str) -> frozenset[str]:
    """The claims the owner confirmed for the brand on Ads > Rules; empty while the guard is off."""
    from ..ads import service as ads_service

    return ads_service.confirmed_claims(brand)


def _live_offer_quietly(brand: str) -> str | None:
    """The live offer the media buyer saved on Ads > Rules; None (logged) when unreadable. Kept
    like an Ads answer (cleared when the offer is saved), so one page opening reads it once
    although the sheet and the claims both use it (reviewer, 17 Dec 2026)."""
    from ..ads import data as ads_data

    try:
        facts = ads_data.answer(("live_offer_facts", brand), lambda: ads_data.offer_facts(brand))
        return facts.get("live_offer") or None
    except SupabaseError as e:
        log.warning("Creative %s: live offer not read (%s)", brand, e.state)
        return None


def _extras(brand: str, ads: list[dict[str, Any]], today: date) -> dict[str, dict[str, Any]]:
    """Creative's own facts per ad: its words, product and the other prints of its collection.
    Kept like an Ads answer (5 minutes, cleared by every Ads sync): building them takes about 0.4 s,
    most of the page's time (measured 9 Dec 2026)."""
    from ..ads import data as ads_data

    lines = tuple(sorted((a["id"], a.get("product_line") or "") for a in ads))
    return ads_data.answer(
        ("version_extras", brand, today, lines, newdb.judging_saves()),
        lambda: _build_extras(brand, dict(lines), today),
    )


def _build_extras(brand: str, lines: dict[str, str], today: date) -> dict[str, dict[str, Any]]:
    from . import patterns as p
    from . import service, tagging

    rows, source, _currency = service._rows(brand, today - timedelta(days=PERIOD_DAYS), today)
    if source == "demo":
        return {}
    by_handle, collections, tags, setup = service._side_by_side(
        lambda: products.by_handle(brand),
        lambda: products.collections(brand),
        lambda: tagging.tags_by_ad(brand),
        lambda: service.rules(brand),
    )
    shown = service._shown_tags(brand, rows, tags, source)  # copies share theirs (22 Dec 2026)
    found = p.ad_performance(rows, shown, by_handle, [], setup["rule"], collections)
    out: dict[str, dict[str, Any]] = {}
    for ad in found:
        handle = ad["tags"].get("product")
        out[ad["adId"]] = {
            "headline": ad.get("headline"),
            "primary_text": ad.get("primaryText"),
            "product_title": ad.get("productTitle") or ad.get("collectionTitle"),
            "product_handle": handle,
            "swaps": _swaps(handle, collections.get(ad["tags"].get("collection") or ""), by_handle),
            "is_bedding": lines.get(ad["adId"]) == "quilt",
        }
    return out


def _swaps(
    handle: str | None, collection: dict[str, Any] | None, by_handle: dict[str, dict[str, Any]]
) -> list[str]:
    """Other active products of the winner's collection, in the collection's order. Every print is
    made to order (owner, 9 Dec 2026), so stock is not checked."""
    if not collection:
        return []
    out = []
    for h in collection.get("product_handles") or []:
        product = by_handle.get(h) or {}
        if h != handle and product.get("active", True) and product.get("title"):
            out.append(str(product["title"]))
        if len(out) >= version_briefs.MOST_SWAPS:
            break
    return out


def _merge(
    row: dict[str, Any], saved: dict[str, Any] | None, block: dict[str, Any], today: date
) -> None:
    """Lay the team's saved fields over one rule-built row (in place: the row is this answer's)."""
    saved = saved or {}
    fixed = row["words_by"] == "rule"
    row.update(
        {
            # No saved status yet: a version already in Meta is uploaded, any other is to do.
            "status": saved.get("status") or ("uploaded" if row["in_meta"] else "todo"),
            "owner": saved.get("owner"),
            "due_date": saved.get("due_date"),
            "note": saved.get("note"),
            "words": row["words"] if fixed else saved.get("words"),
            "words_status": "approved" if fixed else saved.get("words_status") or "none",
            "words_from": "flowmerce" if fixed else saved.get("words_by"),
            "approved_by": None if fixed else saved.get("approved_by"),
            "approved_at": None if fixed else saved.get("approved_at"),
            "updated_at": saved.get("updated_at"),
        }
    )
    unapproved = row["words"] and row["words_status"] != "approved"
    row["problems"] = version_words.problems(row["words"], block, today) if unapproved else []


ID_CHUNK = 250  # version ids in one database address; 30 winners x 8 versions fit in one read


def _saved_quietly(brand: str, ids: list[str]) -> tuple[dict[str, dict[str, Any]], str]:
    """The team's rows and how reading them went: ready, missing or unreachable (logged)."""
    try:
        return _saved(brand, ids), "ready"
    except SupabaseError as e:
        state = "missing" if e.state == "schema_missing" else "unreachable"
        log.warning("Creative %s: version rows not read (%s: %s)", brand, state, e.state)
        return {}, state


def _saved(brand: str, ids: list[str]) -> dict[str, dict[str, Any]]:
    """The saved rows of these versions only, one read for every ID_CHUNK of them; rows of past
    winners stay in the table but are not read. Even with no versions the table is asked, so a
    missing table is noticed."""
    params = [("select", "*"), ("store", f"eq.{store_for(brand)}")]
    out: dict[str, dict[str, Any]] = {}
    for i in range(0, len(ids) or 1, ID_CHUNK):
        part = ",".join(ids[i : i + ID_CHUNK])
        these = ("item_id", f"in.({part})" if part else "is.null")
        rows = products.client().select("version", [*params, these], limit=1000).rows
        out |= {str(r["item_id"]): r for r in rows}
    return out


# ------------------------------------------------------------------ "Brief this ad"
PICK = "pick-"


def _pick_id(kind: str, ad_id: str) -> str:
    return f"{kind}:{PICK}{ad_id}"


def _picked_quietly(brand: str, kind: str) -> set[str]:
    """The ad ids the media buyer put on this kind's briefs by hand (decision 6); none (logged)
    when the saved rows cannot be read. A pick is a creative_version row "<kind>:pick-<ad id>"."""
    params = [
        ("select", "item_id"),
        ("store", f"eq.{store_for(brand)}"),
        ("item_id", f"like.{kind}:{PICK}*"),
    ]
    try:
        rows = products.client().select("version", params, limit=500).rows
    except SupabaseError as e:
        log.warning("Creative %s: hand picks not read (%s)", brand, e.state)
        return set()
    return {str(r["item_id"]).split(PICK, 1)[1] for r in rows}


def pick(brand: str, kind: str, ad_id: str, on: bool, by: str) -> dict[str, Any]:
    """Put an ad on this kind's briefs by hand (`on`), or take it off again. Saving twice is
    harmless: the row is one per ad."""
    _require_on()
    _check_kind(kind)
    if not re.fullmatch(r"\d{1,30}", ad_id):
        raise InputError(f"Unknown ad {ad_id!r}: use the ad's ID from Ads Manager.")
    if on:
        _check_pickable(brand, kind, ad_id)
    item_id = _pick_id(kind, ad_id)
    c = products.client()
    try:
        if on:
            row = {"store": store_for(brand), "item_id": item_id, "kind": kind, "status": "todo"}
            c.upsert_returning("version", [row | {"updated_by": by}], on_conflict="store,item_id")
        else:
            c.delete_returning(
                "version", [("store", f"eq.{store_for(brand)}"), ("item_id", f"eq.{item_id}")]
            )
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(SAVING_NOTES["missing"]) from e
    log.info("Creative %s: %s %s the %s briefs by hand", brand, ad_id, "on" if on else "off", kind)
    return {"ad_id": ad_id, "kind": kind, "picked": on}


def _check_pickable(brand: str, kind: str, ad_id: str) -> None:
    """Refuse, with the reason, an ad this page could never show: not in the brand's account, a
    catalogue ad, or the other format (a pick saved but never shown looked like a broken button)."""
    from ..ads import service as ads_service

    found = [a for a in ads_service.every_ad_lifetime(brand)["ads"] if a["id"] == ad_id]
    if not found:
        raise InputError(
            f"Ad {ad_id} is not in this brand's ad account: copy the Ad ID from Ads Manager."
        )
    why = brief_winners.pick_refusal(kind, found[0])
    if why:
        raise InputError(f"Ad {ad_id} cannot go on the {kind} briefs: {why}.")


# ------------------------------------------------------------------ saving one row
def save(brand: str, item_id: str, changes: Any, by: str) -> dict[str, Any]:
    """Save the status, owner, due date, note or words of one version (only those columns are
    written), or approve its words (`{"approve": true, "seen": <updated_at the page showed>}`).
    Returns the item id, `updated_at` and the fields that changed."""
    _require_on()
    if not isinstance(changes, dict) or not changes:
        raise InputError("Send what to change: status, owner, due_date, note, words or approve.")
    if not ITEM_ID.match(item_id):
        raise InputError(f"Unknown brief row {item_id!r}: reload the page.")
    if "approve" in changes:
        return _approve(brand, item_id, changes, by)
    return _write(brand, item_id, _checked(changes, by), by)


def _checked(changes: dict[str, Any], by: str) -> dict[str, Any]:
    """The changed fields, checked; InputError names the field to correct."""
    out: dict[str, Any] = {}
    for k, v in changes.items():
        if k == "status":
            if v not in STATUSES:
                raise InputError(f"status must be one of {', '.join(STATUSES)}.")
            out[k] = v
        elif k == "due_date":
            out[k] = _due(v)
        elif k in ("owner", "note", "words"):
            out.update(_text(k, v, by))
        else:
            raise InputError(f"Unknown field {k!r}.")
    return out


def _text(k: str, v: Any, by: str) -> dict[str, Any]:
    text = str(v or "").strip()
    limit = {"owner": OWNER_MAX, "note": NOTE_MAX, "words": WORDS_MAX}[k]
    if len(text) > limit:
        raise InputError(f"{k} is longer than {limit} characters.")
    if k != "words":
        return {k: text or None}
    # Words a person typed are a new draft: they must be approved again.
    return {
        "words": text or None,
        "words_status": "draft" if text else "none",
        "words_by": by,
        "approved_by": None,
        "approved_at": None,
    }


def _due(v: Any) -> str | None:
    if v in (None, ""):
        return None
    try:
        return date.fromisoformat(str(v)).isoformat()
    except ValueError:
        raise InputError("due_date must be a date as YYYY-MM-DD.") from None


def _approve(brand: str, item_id: str, changes: dict[str, Any], by: str) -> dict[str, Any]:
    """Approve the words the person saw, in one step: the update only matches when the row still
    has words and was not changed since the page showed it (`seen`, its updated_at)."""
    if changes.get("approve") is not True or set(changes) - {"approve", "seen"}:
        raise InputError("Approve on its own: send approve: true and seen.")
    seen = changes.get("seen")
    code = item_id.split(":", 1)[1]
    if not seen:
        raise InputError(f"{code} has no words to approve yet.")
    if claims_guard_on():
        _check_claims(brand, item_id, str(seen))
    now = datetime.now(UTC).isoformat()
    filters = [
        ("store", f"eq.{store_for(brand)}"),
        ("item_id", f"eq.{item_id}"),
        ("updated_at", f"eq.{seen}"),
        ("words", "not.is.null"),
    ]
    values = {
        "words_status": "approved",
        "approved_by": by,
        "approved_at": now,
        "updated_by": by,
        "updated_at": now,
    }
    c = products.client()
    try:
        hit = c.update_returning("version", filters, values)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(SAVING_NOTES["missing"]) from e
    if not hit:
        raise InputError(
            f"The words of {code} changed since this page opened, or there are "
            "none: reload the page and check them before approving."
        )
    _history_quietly(c, brand, item_id, hit[0], by)
    return {"item_id": item_id, **{k: hit[0].get(k) for k in (*values, "words")}}


def _check_claims(brand: str, item_id: str, seen: str) -> None:
    """Stop the approval when the words the person saw make an unconfirmed claim or name a sale
    that is over (the claims guard, owner 17 Dec 2026). The approval itself only matches these
    same words (`seen`), so the words cannot change between this check and the approval."""
    code = item_id.split(":", 1)[1]
    row = _saved(brand, [item_id]).get(item_id) or {}
    if str(row.get("updated_at") or "") != seen:
        # Refused here, never passed on: the database compares `seen` as a moment, so the same
        # moment written another way would skip this check (reviewer, 17 Dec 2026).
        raise InputError(
            f"The words of {code} changed since this page opened, or there are "
            "none: reload the page and check them before approving."
        )
    block = {
        "confirmed_claims": _confirmed_claims(brand),
        "claims_live_offer": _live_offer_quietly(brand) or "",
    }
    found = version_words.stopping(str(row.get("words") or ""), block, _today(brand))
    if found:
        raise InputError(
            f"{code} cannot be approved yet: " + " ".join(found) + " Change the words first, or "
            "confirm the claim on Ads > Rules if it is true."
        )


def _write(brand: str, item_id: str, row: dict[str, Any], by: str) -> dict[str, Any]:
    """Upsert the changed columns (a new row takes no status, so the page keeps showing "Uploaded
    to Meta" for a version already there), then the history line; NotReadyError when the table is
    missing."""
    key = {"store": store_for(brand), "item_id": item_id, "kind": item_id.split(":", 1)[0]}
    c = products.client()
    try:
        (stored,) = c.upsert_returning(
            "version",
            [{**key, **row, "updated_by": by, "updated_at": datetime.now(UTC).isoformat()}],
            on_conflict="store,item_id",
        )
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise NotReadyError(SAVING_NOTES["missing"]) from e
    _history_quietly(c, brand, item_id, stored, by)
    return {
        "item_id": item_id,
        "updated_at": stored.get("updated_at"),
        **{k: stored.get(k) for k in row},
    }


def _history_quietly(c: Any, brand: str, item_id: str, stored: dict[str, Any], by: str) -> None:
    """One history line per stored change; a failure is logged and the save stands."""
    try:
        c.insert(
            "version_history",
            {
                "store": store_for(brand),
                "item_id": item_id,
                "kind": item_id.split(":", 1)[0],
                **{k: stored.get(k) for k in FIELDS},
                "words_status": stored.get("words_status") or "none",
                "by_user": by,
            },
        )
    except SupabaseError as e:
        log.warning("Creative %s: history line for %s not saved (%s)", brand, item_id, e.state)


def _require_on() -> None:
    if not version_briefs_on():
        raise NotReadyError(OFF_NOTE)


# ------------------------------------------------------------------ Claude drafts one winner
def draft(brand: str, kind: str, code: str, by: str, today: date | None = None) -> dict[str, Any]:
    """Ask Claude for the words of one winner's rows that have no words at all, save them as
    drafts, and return the winner's block as the page shows it."""
    _require_on()
    _check_kind(kind)
    today = today or _today(brand)
    if not claude.configured():
        raise HttpError(
            412,
            "ANTHROPIC_API_KEY is not set on the server, so Claude cannot draft the words.",
            "pending_setup",
        )
    page = briefs(brand, kind, today)
    if not page["saving_ready"]:
        raise NotReadyError(page["saving_note"])  # never pay for words that cannot be kept
    block = next((b for b in page["winners"] if b["code"] == code), None)
    if block is None:
        raise InputError(f"{code} is not on the {kind} briefs any more: reload the page.")
    rows = [r for r in block["rows"] if _needs_words(r)]
    if not rows:
        return dict(block)
    if kind == version_briefs.STATIC and not block.get("live_offer"):
        raise InputError(
            f"{code}: fill in the live offer on Ads > Rules first; every static uses it."
        )
    check_words_cap(brand)
    drafted = draft_words(brand, block, rows, today)
    kept = {r["version_id"]: r for r in rows}
    for vid, d in drafted.items():
        _keep_draft(brand, kept[vid], d["words"], by)
    log.info("Creative %s: Claude drafted %s", brand, ", ".join(sorted(drafted)) or "nothing")
    fresh = briefs(brand, kind, today)
    found: dict[str, Any] = next((b for b in fresh["winners"] if b["code"] == code), block)
    return found


def _keep_draft(brand: str, row: dict[str, Any], words: str, by: str) -> None:
    """Save Claude's words only where the row still has none: a row someone wrote to while Claude
    was working keeps their words (the draft is dropped and logged)."""
    item_id = row["item_id"]
    values = {
        "words": words,
        "words_status": "draft",
        "words_by": "claude",
        "updated_by": by,
        "updated_at": datetime.now(UTC).isoformat(),
    }
    c = products.client()
    store = store_for(brand)
    if row["updated_at"] is None:
        try:
            stored = c.insert_returning(
                "version",
                {"store": store, "item_id": item_id, "kind": item_id.split(":", 1)[0], **values},
            )
        except SupabaseError as e:
            if e.state != "conflict":
                raise
            stored = None
    else:
        filters = [("store", f"eq.{store}"), ("item_id", f"eq.{item_id}"), ("words", "is.null")]
        stored = next(iter(c.update_returning("version", filters, values)), None)
    if stored is None:
        log.info(
            "Creative %s: Claude's draft for %s dropped, someone wrote words first", brand, item_id
        )
        return
    _history_quietly(c, brand, item_id, stored, by)


def check_words_cap(brand: str) -> None:
    """The brand's own weekly cap for briefs (shared with the Ads plan's old-text drafts), then the
    shared Claude limit (429 either way)."""
    spent = agent_budget.spent((version_words.WORDS_KIND,), brand)
    cap = version_words.weekly_cap(_today(brand))
    if spent >= cap:
        raise HttpError(
            429,
            f"This week's Claude allowance for this brand's brief words and ad texts is used up "
            f"(${spent:.2f} of ${cap:.2f}). It resets on "
            "Monday; until then, type the words by hand (an ad text straight into Ads Manager).",
            "daily_limit",
        )
    ai_budget.check(version_words.WORDS_KIND)


def draft_words(
    brand: str, block: dict[str, Any], rows: list[dict[str, Any]], today: date
) -> dict[str, dict[str, Any]]:
    """One Claude call for one ad's words, {version_id: {"words", "problems"}}; its cost is
    recorded whether it worked or not. Shared by the briefs and the Ads plan."""
    try:
        return version_words.draft(brand, block, rows, today, claude._structured)
    finally:
        ai_budget.record(claude.take_usage(), brand, version_words.WORDS_KIND)

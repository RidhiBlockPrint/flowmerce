"""Instagram > Creators: the research list, saves and Forget (owner, 17 Dec 2026; plan:
docs/plans/instagram-creators.md, 2.2 and 2.7, approved "as recommended": phase A, numbers typed by
hand).

A creator is one Instagram account shared by both brands. The team types the numbers, marks four
gates and rates seven criteria; Flowmerce works out the score, the rates and the warnings
(vetting.py). Nothing is scored by AI, nothing is read from Instagram. Only the fields of the
owner's decision 10 are kept: a public contact email and channel, an optional region, never a postal
address or a phone number.

Errors (owner rule, 7 Dec 2026): a bad input, a save from an older copy and Forget fail loudly,
naming the creator by handle and saying what to do. Logs and history name a creator by id, never by
handle or email. The new look's count of gifted rounds falls back quietly: a creator whose count did
not come back gets a plain ring, and the log says why.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import collab_service, collabs, data, gift_send, service, vetting
from . import creator_data as cdata
from . import creator_frame as cf
from .config import BRANDS, new_look_on
from .service import InputError

log = logging.getLogger(__name__)

MAX_NICHES: Final = 10
RESHARE_REMOVED: Final = "Reshare (creator removed)"
NUMBER_FIELDS: Final = ("followers", "median_likes", "median_comments", "median_reel_views")
PERCENT_FIELDS: Final = ("sponsored_share", "audience_us_share")
CREATOR_TEXTS: Final = {
    "display_name": 60,
    "region": 60,
    "decision_note": 500,
    "past_partners": 300,
    "notes": 2000,
}

EMAIL: Final = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
SEARCH: Final = re.compile(r"[^a-z0-9._]")

# "Do not work with" keeps only the handle, the flag and the reason (owner's decision 11).
BLANK_CREATOR: Final[dict[str, Any]] = {
    "display_name": None,
    "region": None,
    "niche_tags": [],
    "found_via": None,
    "contact_channel": None,
    "contact_email": None,
    "follows_us": False,
    "is_customer": False,
    "gates": {},
    "ratings": {},
    "red_flag_ticks": [],
    "decision": vetting.DROP,
    "decision_note": None,
    "recheck_on": None,
    "followers": None,
    "median_likes": None,
    "median_comments": None,
    "median_reel_views": None,
    "sponsored_share": None,
    "past_partners": None,
    "audience_us_share": None,
    "numbers_read_at": None,
    "notes": None,
}


def creators_page(
    brand: str, search: str, decision: str, archived: bool, page: int, now: datetime
) -> dict[str, Any]:
    """A page of the creator list: 50 at a time, searched by handle and filtered on the server."""
    stores = service._stores(brand)
    frame = cf.page_frame(stores, now)
    if decision and decision not in (*vetting.DECISIONS, "do_not_work"):
        raise InputError(
            "Choose a decision: found, proceed, conditional, drop or do not work with."
        )
    look = new_look_on()
    found = cdata.creators(
        stores[0]["workspace_id"],
        brand=None if brand == "all" else brand,
        search=SEARCH.sub("", search.lower())[:30],
        decision=decision,
        archived=archived,
        offset=page * cf.PAGE_SIZE,
        limit=cf.PAGE_SIZE,
        extra=cdata.GIFTED_COUNT if look else cdata.NO_EXTRA,
    )
    rows = [_creator_view(c, frame) for c in found.rows]
    if look:  # the creator ring of the new look (docs/plans/instagram-look.md, 2.5)
        counts = [_gifted_rounds(c) for c in found.rows]
        rows = [{**r, "gifted_rounds": n} for r, n in zip(rows, counts, strict=True)]
    total = found.total or len(rows)
    return {**frame, "creators": rows, "total": total, "page": page, "page_size": cf.PAGE_SIZE}


def _gifted_rounds(c: Mapping[str, Any]) -> int | None:
    """How many of the creator's rounds had their gift sent; None (a plain ring) when the count did
    not come back, which is logged: the list still shows."""
    counted = c.get("gifted")
    if isinstance(counted, list) and counted and isinstance(counted[0].get("count"), int):
        return int(counted[0]["count"])
    log.warning("creator %s: the count of gifted rounds did not come back; plain ring", c.get("id"))
    return None


def creator_page(creator_id: str, now: datetime) -> dict[str, Any]:
    """One creator: every field, score, rates and warnings, their gift rounds and history."""
    return _creator_answer(
        service._id(creator_id, "creator"), cf.page_frame(service._stores("all"), now)
    )


def create_creator(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Add a creator. Its id comes from the page, so the same click saved twice gives one creator;
    a handle already on the list is refused, naming why."""
    creator_id = service._id(body.get("id"), "creator")
    frame = cf.page_frame(service._stores("all"), now)
    workspace = frame["workspace_id"]
    fields = _creator_fields(body, frame, {})
    if not fields.get("handle"):
        raise InputError(
            "Give the creator's Instagram handle (letters, digits, dots, underscores)."
        )
    same = cdata.creator_by_handle(workspace, fields["handle"])
    if same is not None and same["id"] != creator_id:
        raise InputError(cf.already(same))
    row = {
        **fields,
        "id": creator_id,
        "workspace_id": workspace,
        "created_by": by,
        "updated_by": by,
    }
    if same is None:
        try:
            cdata.insert_creator(row)
        except SupabaseError as e:
            if e.state != "conflict":
                raise
            _refuse_other_with_handle(workspace, fields["handle"], creator_id)
        data.add_history(workspace, "creator", creator_id, {"created": True}, by)
    return _creator_answer(creator_id, frame)


def update_creator(creator_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Change a creator's fit, numbers, gates, ratings, decision, owner, archive, or mark them
    "Do not work with" (which keeps only the handle, the flag and the reason)."""
    current = cf.creator_for_change(creator_id)
    frame = cf.page_frame(service._stores("all"), now)
    values = _creator_fields(body, frame, current)
    if not values:
        raise InputError(f"@{current['handle']}: nothing to change.")
    if values.get("handle", current["handle"]) != current["handle"]:
        same = cdata.creator_by_handle(frame["workspace_id"], values["handle"])
        if same is not None:
            raise InputError(cf.already(same))
    saved = cdata.claim_creator(
        current["id"],
        service._version(body),
        {**values, "updated_by": by, "updated_at": data.now_iso()},
    )
    if saved is None:
        raise cf.conflict(current["handle"], cdata.creator(current["id"]) or current)
    if values.get("do_not_work"):
        # Decision 11: only the handle, the flag and the reason stay, so earlier history lines
        # (names, notes, numbers) go too; one line records the flag. Safe to run again.
        cdata.delete_history("creator", [current["id"]])
        data.add_history(frame["workspace_id"], "creator", current["id"], {"do_not_work": True}, by)
    else:
        change = _creator_change(values)
        data.add_history(frame["workspace_id"], "creator", current["id"], change, by)
    return _creator_answer(current["id"], frame)


def forget_creator(creator_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Forget a creator for good (they asked to be forgotten; Full access only, confirmed by typing
    the handle). Their record and history, and their gift rounds' history, are deleted; the rounds
    stay for the results, without the creator, contact fields, notes, post link or code (the code's
    results are written onto the round first); an address held for a gift is deleted first, and
    Forget is refused while such a gift is not settled with Amazon; a reshare post loses the handle
    in its title and its history. One history line, with no handle, records
    who did it. Safe to run again after a failure half-way: each step repeats without harm."""
    current = cf.creator_for_change(creator_id)
    if vetting.normal_handle(body.get("handle")) != current["handle"]:
        raise InputError(f"Type the handle @{current['handle']} to confirm Forget.")
    workspace = current["workspace_id"]
    rounds = cdata.collabs_of_creator(current["id"])
    gift_send.before_forget([r["id"] for r in rounds], current["handle"])
    kept = _results_to_keep(rounds, cf.timings_of(data.settings(workspace)))
    cdata.delete_history("creator", [current["id"]])
    cdata.delete_history("collab", [r["id"] for r in rounds])
    for r in rounds:
        if r.get("reshare_post_id"):
            _rename_reshare(str(r["reshare_post_id"]), by)
        _detach_round(r, kept.get(str(r["id"])), by)
    cdata.delete_creator(current["id"])
    data.add_history(workspace, "creator", current["id"], {"forgotten": True}, by)
    log.info(
        "Instagram: creator %s forgotten with %d gift rounds kept.", current["id"], len(rounds)
    )
    return {"forgotten": current["id"], "rounds_kept": len(rounds)}


def _creator_view(c: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    today = date.fromisoformat(frame["today"])
    return {
        **{k: v for k, v in c.items() if k not in ("workspace_id", "gifted")},
        "score": vetting.score(c.get("ratings") or {}, frame["weights"]),
        "engagement": vetting.engagement_rate(c),
        "views": vetting.view_rate(c),
        "warnings": vetting.red_flags(c, frame["thresholds"], today),
        "allowed": list(vetting.allowed_decisions(c.get("gates") or {})),
    }


def _creator_answer(creator_id: str, frame: dict[str, Any]) -> dict[str, Any]:
    c = cdata.creator(creator_id) or cf.missing("creator", creator_id)
    rounds = cdata.collabs_of_creator(creator_id)
    on_round = {k: c.get(k) for k in ("handle", "display_name", "do_not_work")}  # as on a round
    return {
        **frame,
        "creator": _creator_view(c, frame),
        "rounds": [collab_service.collab_view({**r, "creator": on_round}, frame) for r in rounds],
        "history": data.history([creator_id]),
    }


def _creator_fields(
    body: dict[str, Any], frame: dict[str, Any], current: Mapping[str, Any]
) -> dict[str, Any]:
    """The creator fields the body changes, checked. A new decision (or new gates) must fit the
    gates; "Do not work with" blanks everything but the handle, the flag and the reason."""
    out: dict[str, Any] = {}
    if "handle" in body:
        out["handle"] = vetting.normal_handle(body.get("handle"))
        if not out["handle"]:
            raise InputError(
                "Give the creator's Instagram handle (letters, digits, dots, underscores)."
            )
    if body.get("do_not_work"):
        reason = service._text(body.get("do_not_work_reason"), "reason", 300)
        if not reason:
            raise InputError("Say why the team should not work with this creator.")
        return {**out, **BLANK_CREATOR, "do_not_work": True, "do_not_work_reason": reason}
    out |= _creator_texts(body)
    out |= _creator_choices(body, frame, current)
    out |= _creator_numbers(body, frame)
    out |= _creator_judgement(body, frame, current)
    if "do_not_work" in body:
        out |= {"do_not_work": False, "do_not_work_reason": None}
    return out


def _creator_texts(body: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {
        f: service._text(body.get(f), f, n) or None for f, n in CREATOR_TEXTS.items() if f in body
    }
    if "contact_email" in body:
        email = service._text(body.get("contact_email"), "contact email", 200)
        if email and not EMAIL.fullmatch(email):
            raise InputError("The contact email does not look like an email address.")
        out["contact_email"] = email or None
    for flag in ("follows_us", "is_customer", "archived"):
        if flag in body:
            out[flag] = bool(body.get(flag))
    if "owner_id" in body:
        out["owner_id"] = service._optional_id(body.get("owner_id"), "person")
    return out


def _creator_choices(
    body: dict[str, Any], frame: dict[str, Any], current: Mapping[str, Any]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "brands" in body:
        if body.get("brands") not in (*BRANDS, "both"):
            raise InputError("Mark the creator for Ridhi, Cotton Print Club or both.")
        out["brands"] = body["brands"]
    if "found_via" in body:
        out["found_via"] = cf.list_value(
            body.get("found_via"), "found_via", frame, current.get("found_via")
        )
    if "contact_channel" in body:
        out["contact_channel"] = cf.list_value(
            body.get("contact_channel"), "channel", frame, current.get("contact_channel")
        )
    if "niche_tags" in body:
        tags = body.get("niche_tags")
        if not isinstance(tags, list) or len(tags) > MAX_NICHES:
            raise InputError(f"Niches: a list of at most {MAX_NICHES}.")
        had = set(current.get("niche_tags") or [])
        out["niche_tags"] = [
            cf.list_value(t, "niche", frame, t if t in had else None) for t in tags
        ]
    if "red_flag_ticks" in body:
        ticks = body.get("red_flag_ticks")
        if not isinstance(ticks, list) or not set(ticks) <= set(vetting.TICKED_FLAGS):
            raise InputError("Tick red flags from the list.")
        out["red_flag_ticks"] = sorted(set(ticks))
    return out


def _creator_numbers(body: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    """Typed numbers; any of them given dates the numbers today, so "older than 30 days" counts
    from the last time someone typed them."""
    out: dict[str, Any] = {}
    for f in NUMBER_FIELDS:
        if f in body:
            out[f] = cf.whole(body.get(f), f.replace("_", " "), 0, 2_000_000_000)
    for f in PERCENT_FIELDS:
        if f in body:
            out[f] = cf.whole(body.get(f), f.replace("_", " "), 0, 100)
    if out:
        out |= {"numbers_read_at": frame["today"], "numbers_source": "typed"}
    return out


def _creator_judgement(
    body: dict[str, Any], frame: dict[str, Any], current: Mapping[str, Any]
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "gates" in body:
        out["gates"] = _gates(body.get("gates"), current.get("gates") or {})
    if "ratings" in body:
        out["ratings"] = _ratings(body.get("ratings"), current.get("ratings") or {})
    if "recheck_on" in body:
        out["recheck_on"] = cf.typed_day(body["recheck_on"], "re-check date", frame["today"])
    if "decision" in body or "gates" in body:
        decision = str(body.get("decision") or current.get("decision") or vetting.FOUND)
        allowed = vetting.allowed_decisions(out.get("gates", current.get("gates") or {}))
        if decision not in allowed:
            raise InputError(_why_not(decision, allowed))
        out["decision"] = decision
        recheck = out.get("recheck_on", current.get("recheck_on"))
        if decision in (vetting.PROCEED, vetting.CONDITIONAL) and not recheck:
            days = frame["timings"]["recheck_days"]
            out["recheck_on"] = (
                date.fromisoformat(frame["today"]) + timedelta(days=days)
            ).isoformat()
    return out


def _gates(value: Any, current: Mapping[str, Any]) -> dict[str, str]:
    if not isinstance(value, dict) or not set(value) <= set(vetting.GATES):
        raise InputError("Gates: one of pass, fail or not known for each of the four.")
    if not set(value.values()) <= set(vetting.GATE_STATES):
        raise InputError("Each gate is pass, fail or not known.")
    return {**current, **value}


def _ratings(value: Any, current: Mapping[str, Any]) -> dict[str, int]:
    if not isinstance(value, dict) or not set(value) <= set(vetting.CRITERIA):
        raise InputError("Ratings: 0 to 5 for each criterion.")
    out = dict(current)
    for key, rating in value.items():
        if rating is None or rating == "":
            out.pop(key, None)
            continue
        out[key] = cf.whole(rating, vetting.CRITERION_LABELS[key], 0, vetting.TOP_RATING)
    return out


def _why_not(decision: str, allowed: tuple[str, ...]) -> str:
    if vetting.PROCEED in allowed:
        return "Choose found, proceed, conditional or drop."
    if vetting.CONDITIONAL in allowed:
        return "A gate is not known yet: the decision can be conditional at most."
    return "A gate failed: the creator can only be dropped or left as found."


def _results_to_keep(
    rounds: list[dict[str, Any]], timings: Mapping[str, int]
) -> dict[str, dict[str, Any]]:
    """The code results to write onto each round before its code is blanked. Sales that are not set
    up (no table, unknown column) have no results to keep (logged); any other failure stops Forget
    before anything is deleted."""
    out: dict[str, dict[str, Any]] = {}
    coded = [r for r in rounds if r.get("discount_code") and r.get("kept_code_orders") is None]
    for store_id in {str(r["store_id"]) for r in coded}:
        mine = [r for r in coded if str(r["store_id"]) == store_id]
        codes = sorted({str(r["discount_code"]) for r in mine})
        windows = collabs.code_windows(
            cdata.collabs_with_codes(store_id, codes), timings["code_window_days"]
        )
        spans = [windows[str(r["id"])] for r in mine if str(r["id"]) in windows]
        if not spans:
            continue
        try:
            sales = cdata.code_sales(
                store_id, codes, min(a for a, _ in spans), max(b for _, b in spans)
            )
        except SupabaseError as e:
            if e.state not in ("schema_missing", "bad_request"):
                raise
            log.warning(
                "Instagram Forget: code sales not set up for store %s (%s).", store_id, e.state
            )
            continue
        out |= collabs.code_results(mine, windows, sales)
    return out


def _detach_round(r: dict[str, Any], kept: Mapping[str, Any] | None, by: str) -> None:
    values: dict[str, Any] = {
        "creator_id": None,
        "channel": None,
        "notes": None,
        "posted_url": None,
        "content_file_url": None,  # a link to their own photos and videos (owner, 18 Dec 2026)
        "discount_code": None,
        "updated_by": by,
        "updated_at": data.now_iso(),
    }
    if kept is not None:
        values |= {
            "kept_code_orders": int(kept["orders"]),
            "kept_code_net_cents": int(kept["net_cents"]),
            "kept_currency": str(kept["currency"]) or None,
        }
    if cdata.claim_collab(str(r["id"]), int(r["version"]), values) is None:
        raise SupabaseError(
            "conflict", "A gift round changed while forgetting: press Forget again to finish."
        )


def _rename_reshare(post_id: str, by: str) -> None:
    """The reshare post keeps its place in the calendar; the handle leaves its title and history."""
    post = data.post(post_id)
    if post is not None and post["title"] != RESHARE_REMOVED:
        values = {"title": RESHARE_REMOVED, "updated_by": by, "updated_at": data.now_iso()}
        if data.claim_post(post_id, int(post["version"]), values) is None:
            raise SupabaseError(
                "conflict", "The reshare post changed while forgetting: press Forget again."
            )
    for line in cdata.post_history(post_id):
        change = dict(line.get("change") or {})
        named = [k for k in ("created", "title") if isinstance(change.get(k), str)]
        if named:
            cdata.set_history_change(
                int(line["id"]), {**change, **dict.fromkeys(named, RESHARE_REMOVED)}
            )


def _refuse_other_with_handle(workspace: str, handle: str, creator_id: str) -> None:
    """After a refused insert: the same click saved twice is fine; another creator with the same
    handle (saved a moment ago by someone else) is refused."""
    same = cdata.creator_by_handle(workspace, handle)
    if same is not None and same["id"] != creator_id:
        raise InputError(cf.already(same))


def _creator_change(values: Mapping[str, Any]) -> dict[str, Any]:
    """The history line: the fields changed, the contact email only as "changed"."""
    change = service._changed(dict(values))
    if "contact_email" in change:
        change["contact_email"] = "changed"
    return change

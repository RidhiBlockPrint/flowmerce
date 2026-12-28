"""Instagram > Collaborations: barter gift rounds, their results and Today's Creators group (owner,
17 Dec 2026; plan: docs/plans/instagram-creators.md, 2.3-2.6, approved "as recommended").

Barter only: products for content, never money; the only money is a gift's own cost, typed by the
team. The team presses what happened and the server dates it (owner, 24 Dec 2026; round_steps.py);
a real gift order dates Gift sent (gift_send.py) and Amazon's delivery dates the arrival
(gift_arrivals.py). The team makes a creator's discount code in Shopify; its orders are read from
the sales the Sync job already stores, never from Shopify. "Plan a reshare" puts a post in the
part 1 calendar through part 1's own create-post rule.

Errors (owner rule, 7 Dec 2026): a bad input or a save from an older copy fails loudly, naming the
creator; code sales that cannot be read show "not available" while the rest of the page shows
(logged); Today leaves its Creators group out while the tables are missing (logged).
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import (
    collabs,
    data,
    gift_address,
    gift_links,
    outreach_weeks,
    round_steps,
    service,
    vetting,
    workflow,
)
from . import creator_data as cdata
from . import creator_frame as cf
from .config import TEAM_TIMEZONE, gift_send_on
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

PERIODS: Final = (30, 90, 365)
RESULT_ROWS: Final = 50
MAX_GIFT_CENTS: Final = 10_000_000
REMOVED: Final = "Removed creator"
COLLAB_TEXTS: Final = {"not_posted_reason": 300, "notes": 2000}
COLLAB_FLAGS: Final = ("disclosure_ok", "partnership_label_ok", "ad_code_received", "archived")
CLOSE_OUTCOMES: Final = ("repeat", "one_off", "do_not_work")
CODE: Final = re.compile(r"[A-Za-z0-9-]{2,40}")


def collabs_page(brand: str, group: str, period: int, page: int, now: datetime) -> dict[str, Any]:
    """Collaborations: the period's results for the brand, then a page of gift rounds in one stage
    group (every group but Closed when none is named), each with what is due next."""
    if group and group not in collabs.GROUPS:
        raise InputError(f"Choose a group: {', '.join(collabs.GROUPS)}.")
    if period not in PERIODS:
        raise InputError(f"Choose a period of {', '.join(map(str, PERIODS))} days.")
    stores = service._stores(brand)
    ids = [s["id"] for s in stores]
    stages = collabs.GROUPS[group] if group else _open_stages()
    # The frame, the page of rounds and the period's rounds do not wait on each other, so they are
    # read side by side; the code sales need the period's rounds and come after (owner, 18 Dec).
    first, last = _results_span(now, period)
    frame, found, gifted = together(
        lambda: cf.page_frame(stores, now),
        lambda: cdata.collabs(
            ids, stages=stages, archived=False, offset=page * cf.PAGE_SIZE, limit=cf.PAGE_SIZE
        ),
        lambda: cdata.collabs_gifted(ids, first, last),
    )
    rows = [collab_view(r, frame) for r in found.rows]
    return {
        **frame,
        "collabs": rows,
        "total": found.total or len(rows),
        "page": page,
        "page_size": cf.PAGE_SIZE,
        "group": group,
        "results": _results(stores, frame, period, gifted),
    }


def outreach_weeks_page(brand: str, now: datetime) -> dict[str, Any]:
    """Weekly outreach: the last eight weeks per brand (outreach_weeks.py). Read only when the
    team opens the card, so Collaborations opens as fast as before."""
    stores = service._stores(brand)
    today = workflow.team_today(now, TEAM_TIMEZONE)
    rounds = cdata.collabs_changed_since([s["id"] for s in stores], outreach_weeks.first_day(today))
    return {
        "today": today.isoformat(),
        # False when the read stopped at its limit: the card then says its counts may be low.
        "read_all": len(rounds) < cdata.RESULTS_LIMIT,
        "brands": {
            service._brand_of(s["id"]): outreach_weeks.weekly(
                [r for r in rounds if r["store_id"] == s["id"]], today
            )
            for s in stores
        },
    }


def collab_page(collab_id: str, now: datetime) -> dict[str, Any]:
    """One gift round: its fields, stages, what is due next, its code's results and history."""
    return _collab_answer(
        service._id(collab_id, "gift round"), cf.page_frame(service._stores("all"), now)
    )


def today_groups(
    stores: list[dict[str, Any]], owner: str | None, today: date, frame: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]] | None:
    """Today's Creators group: the person's (or everyone's) gift-round reminders and creator
    re-checks in Late / Today / Next 7 days. `frame` carries the days off and the settings Today
    has already read. None, logged, while the part 2 tables are missing: Today then simply leaves
    the group out."""
    try:
        return _today_groups(stores, owner, today, frame)
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        log.warning("Instagram Today: the creator tables are missing; Creators left out.")
        return None


def _today_groups(
    stores: list[dict[str, Any]], owner: str | None, today: date, frame: Mapping[str, Any]
) -> dict[str, list[dict[str, Any]]]:
    workspace = stores[0]["workspace_id"]
    timings, days_off = cf.timings_of(frame["stored"]), frame["days_off"]
    items = []
    for r in cdata.open_collabs([s["id"] for s in stores], owner):
        for rem in collabs.reminders(r, timings, days_off, today):
            items.append({**rem, **_round_ref(r)})
    brands = {service._brand_of(s["id"]) for s in stores} | {"both"}
    until = today + timedelta(days=workflow.TODAY_HORIZON_DAYS)
    for c in cdata.rechecks_due(workspace, until, owner):
        if c["brands"] in brands:
            items.append(_recheck_item(c, days_off))
    return collabs.reminder_groups(items, today)


def create_collab(body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Start a gift round with a creator for one brand, shortlisted today. Its id comes from the
    page, so the same click saved twice gives one round."""
    collab_id = service._id(body.get("id"), "gift round")
    creator = cf.creator_for_change(str(body.get("creator_id") or ""))
    store = service._one_store(body.get("brand"))
    brand = service._brand_of(store["id"])
    frame = cf.page_frame(service._stores("all"), now)
    if creator["do_not_work"]:
        raise InputError(cf.already(creator))
    rounds = cdata.collabs_of_creator(creator["id"])
    if any(r.get("close_outcome") == "do_not_work" and r["id"] != collab_id for r in rounds):
        raise InputError(
            f"@{creator['handle']}: a gift round was closed as Do not work with, so no new round "
            "starts. Change that round's outcome first if the team now wants to work with them."
        )
    if creator["brands"] not in (brand, "both"):
        raise InputError(
            f"@{creator['handle']} is marked for the other brand only: change that first."
        )
    earlier = [r for r in rounds if r["store_id"] == store["id"]]
    if any(r["id"] == collab_id for r in earlier):
        return _collab_answer(collab_id, frame)
    stages = {"shortlisted": {"on": frame["today"]}}
    row = {
        "id": collab_id,
        "workspace_id": store["workspace_id"],
        "creator_id": creator["id"],
        "store_id": store["id"],
        "round": len(earlier) + 1,
        "stage": collabs.stage_of(stages),
        "stages": stages,
        "owner_id": service._optional_id(body.get("owner_id"), "person") or creator.get("owner_id"),
        "created_by": by,
        "updated_by": by,
    }
    try:
        cdata.insert_collab(row)
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return _collab_answer(collab_id, frame)
    data.add_history(store["workspace_id"], "collab", collab_id, {"created": row["round"]}, by)
    return _collab_answer(collab_id, frame)


def update_collab(collab_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Date or skip a stage, change the owner, prints, code, gift cost, post, rights or notes, or
    archive the round."""
    current = _collab_for_change(collab_id)
    frame = cf.page_frame(service._stores("all"), now)
    values = _collab_fields(body, frame, current)
    if not values:
        raise InputError(f"{_who_in(current)}: nothing to change.")
    change = _collab_change(values)
    values |= gift_links.answer_to_forget(current, values)
    saved = cdata.claim_collab(
        current["id"],
        service._version(body),
        {**values, "updated_by": by, "updated_at": data.now_iso()},
    )
    if saved is None:
        raise cf.conflict(_who_in(current), cdata.collab(current["id"]) or current)
    data.add_history(current["workspace_id"], "collab", current["id"], change, by)
    return _collab_answer(current["id"], frame)


def plan_reshare(collab_id: str, body: dict[str, Any], by: str, now: datetime) -> dict[str, Any]:
    """Plan a reshare of the creator's post in the part 1 calendar (purpose Community), linked to
    the round. The post's id comes from the page: pressed twice, one post."""
    current = _collab_for_change(collab_id)
    post_id = service._id(body.get("post_id"), "post")
    if current.get("reshare_post_id") and current["reshare_post_id"] != post_id:
        raise InputError(
            f"{_who_in(current)}: a reshare is already planned; open it in the calendar."
        )
    frame = cf.page_frame(service._stores("all"), now)
    fmt = cf.list_value(body.get("format"), "format", frame, None) or "reel"
    purpose = (
        "community"
        if cf.in_list("purpose", "community", frame)
        else frame["lists"]["purpose"][0]["key"]
    )
    label = cf.label_of(frame, "format", current.get("posted_format") or fmt)
    post = {
        "id": post_id,
        "brand": service._brand_of(current["store_id"]),
        "title": f"Reshare {_who_in(current)}'s {label}"[:300],
        "format": fmt,
        "purpose": purpose,
        "publish_day": body.get("publish_day"),
        "publish_time": body.get("publish_time"),
    }
    service.create_post(post, by, now)
    if current.get("reshare_post_id") != post_id:
        saved = cdata.claim_collab(
            current["id"],
            service._version(body),
            {"reshare_post_id": post_id, "updated_by": by, "updated_at": data.now_iso()},
        )
        if saved is None:
            raise cf.conflict(_who_in(current), cdata.collab(current["id"]) or current)
        data.add_history(current["workspace_id"], "collab", current["id"], {"reshare": True}, by)
    return _collab_answer(current["id"], frame)


def collab_view(r: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    today = date.fromisoformat(frame["today"])
    due = collabs.content_due(r, frame["timings"], frame["days_off"])
    nxt = collabs.reminders(r, frame["timings"], frame["days_off"], today)
    return {
        **{k: v for k, v in r.items() if k != "workspace_id"},
        "brand": service._brand_of(r["store_id"]),
        "handle": (r.get("creator") or {}).get("handle"),
        "content_due": due.isoformat() if due else None,
        "content_due_by_hand": bool(r.get("content_due_on")),
        "next": [{**n, "due_on": n["due_on"].isoformat()} for n in nxt],
    }


def _collab_answer(collab_id: str, frame: dict[str, Any]) -> dict[str, Any]:
    r = cdata.collab(collab_id) or cf.missing("gift round", collab_id)
    view = collab_view(r, frame)
    sales = _round_sales(r, frame)
    return {
        **frame,
        "collab": {**view, "code": sales, "steps": _steps(r, frame)},
        "address_link": gift_address.link_view(collab_id, datetime.now(UTC)),
        "gifts": gift_links.round_section(r, sales),
        "history": data.history([collab_id]),
    }


def _steps(r: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any]:
    """The round's status line and what to press next (round_steps.py)."""
    today = date.fromisoformat(frame["today"])
    due = collabs.reminders(r, frame["timings"], frame["days_off"], today)
    return round_steps.round_steps(r, due, today, send_gift=gift_send_on())


def _round_sales(r: dict[str, Any], frame: dict[str, Any]) -> dict[str, Any] | None:
    """The round's code results for its window, or None (no code or no gift date yet). Sales that
    cannot be read come back as {"available": False}."""
    rounds = (
        cdata.collabs_with_codes(r["store_id"], [r["discount_code"]])
        if r.get("discount_code")
        else [r]
    )
    windows = collabs.code_windows(rounds, frame["timings"]["code_window_days"])
    window = windows.get(str(r["id"]))
    if r.get("kept_code_orders") is not None:
        return {
            **collabs.code_results([r], {}, [])[str(r["id"])],
            "available": True,
            "window": None,
        }
    if window is None:
        return None
    sales = _sales_quietly(r["store_id"], [r["discount_code"]], *window, frame)
    if sales is None:
        return {"available": False}
    got = collabs.code_results([r], windows, sales)[str(r["id"])]
    return {**got, "available": True, "window": [window[0].isoformat(), window[1].isoformat()]}


def _results_span(now: datetime, days: int) -> tuple[date, date]:
    """The gift dates the period's results read: the period up to today. Known before the settings
    are read, so the rounds are read beside them. A round dated after today is not needed: it could
    only cut an earlier window after today, and code sales are counted up to today."""
    today = workflow.team_today(now, TEAM_TIMEZONE)
    return today - timedelta(days=days - 1), today


def _results(
    stores: list[dict[str, Any]], frame: dict[str, Any], days: int, rounds: list[dict[str, Any]]
) -> dict[str, Any]:
    """The period's four figures per brand and the per-creator table, from the rounds whose gift was
    sent in the period (`rounds`: the rounds of `_results_span`, read up to today)."""
    today = date.fromisoformat(frame["today"])
    first = today - timedelta(days=days - 1)
    code, available = period_code_results(stores, frame, rounds)
    return {
        "days": days,
        "first": first.isoformat(),
        "last": today.isoformat(),
        "sales_available": available,
        "brands": {
            service._brand_of(s["id"]): _figures(
                [r for r in rounds if r["store_id"] == s["id"]], code
            )
            for s in stores
        },
        "creators": _per_creator(rounds, code),
    }


def period_code_results(
    stores: list[dict[str, Any]], frame: dict[str, Any], rounds: list[dict[str, Any]]
) -> tuple[dict[str, dict[str, Any]], bool]:
    """Each round's code orders and net sales inside its window, by round id, and whether every
    store's sales could be read. Also used by the results on Gift orders, so both pages agree."""
    windows = collabs.code_windows(rounds, frame["timings"]["code_window_days"])
    sales, available = _period_sales(stores, rounds, windows, frame)
    return collabs.code_results(rounds, windows, sales), available


def _period_sales(
    stores: list[dict[str, Any]],
    rounds: list[dict[str, Any]],
    windows: Mapping[str, tuple[date, date]],
    frame: dict[str, Any],
) -> tuple[list[dict[str, Any]], bool]:
    reads = [_store_sales(s["id"], rounds, windows, frame) for s in stores]
    got = together(*(read for read in reads if read is not None))
    return [row for rows in got if rows is not None for row in rows], None not in got


def _store_sales(
    store_id: str,
    rounds: list[dict[str, Any]],
    windows: Mapping[str, tuple[date, date]],
    frame: dict[str, Any],
) -> Callable[[], list[dict[str, Any]] | None] | None:
    """One store's code-sales read, to run beside the other store's; None when no round of the
    store has a code window (nothing to read)."""
    coded = [r for r in rounds if r["store_id"] == store_id and str(r["id"]) in windows]
    if not coded:
        return None
    codes = sorted({str(r["discount_code"]) for r in coded}, key=str.casefold)
    spans = [windows[str(r["id"])] for r in coded]
    first, last = min(a for a, _ in spans), max(b for _, b in spans)
    return lambda: _sales_quietly(store_id, codes, first, last, frame)


def _sales_quietly(
    store_id: str, codes: list[str], first: date, last: date, frame: dict[str, Any]
) -> list[dict[str, Any]] | None:
    """The code sales, or None (logged) when they cannot be read: the page shows "not available"
    and everything else."""
    last = min(last, date.fromisoformat(frame["today"]))
    if last < first:
        return []
    try:
        return cdata.code_sales(store_id, codes, first, last)
    except SupabaseError as e:
        log.warning("Instagram: code sales for store %s could not be read (%s).", store_id, e.state)
        return None


def _figures(rounds: list[dict[str, Any]], code: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Gifts sent, posts received, code orders and net sales, and the typed gift costs with the
    posts of those same rounds (cost per post counts only rounds with a cost)."""
    posted = [r for r in rounds if collabs.dated(r.get("stages") or {}, "posted")]
    costed = [r for r in rounds if r.get("gift_cost_cents") is not None]
    results = [code[str(r["id"])] for r in rounds if str(r["id"]) in code]
    return {
        "gifts": len(rounds),
        "posts": len(posted),
        "code_orders": sum(int(x["orders"]) for x in results),
        "net": collabs.money_total(results),
        "cost_cents": sum(int(r["gift_cost_cents"]) for r in costed),
        "costed_posts": sum(1 for r in costed if r in posted),
        "costed_rounds": len(costed),
    }


def _per_creator(
    rounds: list[dict[str, Any]], code: Mapping[str, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """One line per creator: the most code orders first, then the most posts, then the highest
    engagement (owner, 18 Dec 2026: who brought the most purchases and engagement, so a creator
    who posted ranks above one who only took the gift); forgotten creators share one line."""
    lines: dict[str, list[dict[str, Any]]] = {}
    for r in rounds:
        lines.setdefault(str(r.get("creator_id") or ""), []).append(r)
    out: list[dict[str, Any]] = []
    for creator_id, mine in lines.items():
        results = [code[str(r["id"])] for r in mine if str(r["id"]) in code]
        creator = (mine[0].get("creator") or {}) if creator_id else {}
        out.append(
            {
                "creator_id": creator_id or None,
                "handle": creator.get("handle"),
                "label": None if creator_id else REMOVED,
                "rounds": len(mine),
                "posts": sum(1 for r in mine if collabs.dated(r.get("stages") or {}, "posted")),
                "code_orders": sum(int(x["orders"]) for x in results),
                "net": collabs.money_total(results),
                "rights_given": sum(
                    1 for r in mine if collabs.dated(r.get("stages") or {}, "rights_given")
                ),
                "engagement": vetting.engagement_rate(creator),
            }
        )
    out.sort(
        key=lambda x: (
            -int(x["code_orders"]),
            -int(x["posts"]),
            -(x["engagement"] if x["engagement"] is not None else -1.0),
            str(x["handle"] or "~"),
        )
    )
    return out[:RESULT_ROWS]


def _round_ref(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "collab_id": r["id"],
        "creator_id": r.get("creator_id"),
        "handle": (r.get("creator") or {}).get("handle"),
        "brand": service._brand_of(r["store_id"]),
        "owner_id": r.get("owner_id"),
    }


def _recheck_item(c: dict[str, Any], days_off: list[int]) -> dict[str, Any]:
    return {
        "kind": "recheck",
        "label": "Re-check",
        "due_on": collabs.on_working_day(date.fromisoformat(str(c["recheck_on"])[:10]), days_off),
        "collab_id": None,
        "creator_id": c["id"],
        "handle": c["handle"],
        "brand": c["brands"],
        "owner_id": c.get("owner_id"),
    }


def _open_stages() -> tuple[str, ...]:
    return tuple(s for g, stages in collabs.GROUPS.items() if g != "closed" for s in stages)


def _collab_fields(
    body: dict[str, Any], frame: dict[str, Any], current: Mapping[str, Any]
) -> dict[str, Any]:
    """The round fields the body changes, checked. Stages arrive one or more at a time and are
    merged into the stored ones; the stage and the Gift sent date follow from them."""
    out: dict[str, Any] = {
        f: service._text(body.get(f), f, n) or None for f, n in COLLAB_TEXTS.items() if f in body
    }
    out |= {f: bool(body.get(f)) for f in COLLAB_FLAGS if f in body}
    if "owner_id" in body:
        out["owner_id"] = service._optional_id(body.get("owner_id"), "person")
    if "channel" in body:
        out["channel"] = cf.list_value(
            body.get("channel"), "channel", frame, current.get("channel")
        )
    if "posted_format" in body:
        out["posted_format"] = cf.list_value(
            body.get("posted_format"), "format", frame, current.get("posted_format")
        )
    if "products" in body:
        out["products"] = service._links(body.get("products"), "prints", ("id", "title"))
    if "posted_url" in body:
        out["posted_url"] = service._instagram_url(body.get("posted_url"))
    if "content_file_url" in body:
        out["content_file_url"] = service._https_url(
            body.get("content_file_url"), "content file link"
        )
    for f, what in (("content_due_on", "content due date"), ("rights_until", "rights until date")):
        if f in body:
            out[f] = cf.typed_day(body[f], what, frame["today"])
    if "close_outcome" in body:
        if body.get("close_outcome") not in (*CLOSE_OUTCOMES, None, ""):
            raise InputError("Close as repeat partner, one-off or do not work with.")
        out["close_outcome"] = body.get("close_outcome") or None
    if "discount_code" in body:
        out["discount_code"] = _code(body.get("discount_code"))
    if "gift_cost" in body:
        out["gift_cost_cents"] = _amount_cents(body.get("gift_cost"))
    stages = current.get("stages") or {}
    if "stages" in body:
        stages = _stages(body.get("stages"), stages, frame["today"])
    # A stage the body itself dates or clears is the person's answer: nothing dates it for them
    # (Undo clears Posted or Closed while it puts an earlier link or outcome back).
    answered = body.get("stages") or {}
    new_link = out.get("posted_url") not in (None, current.get("posted_url"))
    posting = new_link and "posted" not in answered and not collabs.done(stages, "posted")
    if posting:
        # The link to their post is the proof that they posted, so the date is not asked for too
        # (owner, 24 Dec 2026). A date or a Skipped tick already there stays.
        stages = {k: v for k, v in stages.items() if k != "not_posted"}
        stages["posted"] = {"on": frame["today"]}
    ended = bool(out.get("close_outcome")) and "closed" not in answered
    closing = ended and not collabs.done(stages, "closed")
    if closing:
        # Closed as repeat, one-off or do not work with: the round is closed today, so it stops
        # reminding and leaves the open list (the Closed date can still be changed).
        stages = {**stages, "closed": {"on": frame["today"]}}
    if "stages" in body or posting or closing:
        out |= _stage_fields(stages)
    return out


def _stage_fields(stages: dict[str, Any]) -> dict[str, Any]:
    """The stages with what follows from them: the current stage and the Gift sent date."""
    sent = collabs.gift_sent_on(stages)
    return {
        "stages": stages,
        "stage": collabs.stage_of(stages),
        "gift_sent_on": sent.isoformat() if sent else None,
    }


def _stages(value: Any, current: Mapping[str, Any], today: str) -> dict[str, Any]:
    """Stages merged: {stage: {"on": date}} dates it, {"today": true} dates it on the day of saving
    (a page may have been open since yesterday), {"skipped": true} skips it, null clears it.
    A date more than DATE_RANGE_YEARS from today is refused."""
    if not isinstance(value, dict) or not set(value) <= set(collabs.STAGES):
        raise InputError("Stages: a date, Skipped or nothing for stages from the list.")
    out = dict(current)
    for stage, entry in value.items():
        if entry is None:
            out.pop(stage, None)
        elif isinstance(entry, dict) and entry.get("skipped"):
            out[stage] = {"skipped": True}
        elif isinstance(entry, dict) and entry.get("today") is True:
            out[stage] = {"on": today}
        elif isinstance(entry, dict):
            label = collabs.STAGE_LABELS[stage]
            on = cf.typed_day(entry.get("on"), f"{label} date", today)
            if on is None:
                raise InputError(f"Give the {label} date as YYYY-MM-DD.")
            out[stage] = {"on": on}
        else:
            raise InputError(f"{collabs.STAGE_LABELS[stage]}: a date or Skipped.")
    return out


def _code(value: Any) -> str | None:
    code = str(value or "").strip()
    if code and not CODE.fullmatch(code):
        raise InputError("A discount code is 2-40 letters, digits or dashes, as made in Shopify.")
    return code or None


def _amount_cents(value: Any) -> int | None:
    """A gift cost typed like 24.50 (the shop's currency) as whole cents, rounded once."""
    text = str(value if value is not None else "").strip().replace(",", "")
    if not text:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        raise InputError("Type the gift's cost as an amount, like 24.50.") from None
    if not amount.is_finite() or abs(amount) > MAX_GIFT_CENTS:
        # NaN, Infinity and huge exponents cannot be rounded to cents.
        raise InputError("The gift's cost must be from 0 to 100,000.")
    cents = cdata.cents(amount)
    if not 0 <= cents <= MAX_GIFT_CENTS:
        raise InputError("The gift's cost must be from 0 to 100,000.")
    return cents


def _collab_for_change(collab_id: str) -> dict[str, Any]:
    return cdata.collab(service._id(collab_id, "gift round")) or cf.missing("gift round", collab_id)


def _who_in(r: Mapping[str, Any]) -> str:
    handle = (r.get("creator") or {}).get("handle")
    return f"@{handle}" if handle else REMOVED


def _collab_change(values: Mapping[str, Any]) -> dict[str, Any]:
    change = service._changed(
        {k: v for k, v in values.items() if k not in ("stage", "gift_sent_on")}
    )
    if "stages" in change:
        change["stages"] = sorted(values["stages"])
    return change

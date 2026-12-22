"""Instagram > a gift round's Amazon links and the weekly Attribution report (owner, 22 Dec 2026,
L5 and "build part 4"; docs/plans/instagram-gift-go-live.md, 2.5 and 2.6).

Someone with the Amazon Ads login makes one tagged link per gift, named with the gift number, and
pastes it on the round. Once a week they upload Amazon's Attribution report; its rows find their
gift by that number, and a person links the names that hold none. A typed gift cost is asked about
once: is it the same gift as the round's real order?

Errors: a link, a report, a removal and an answer that is not saved fail loudly, naming the gift or
the days; a report is saved whole or not at all. Quiet: the round's own panel still opens when this
section cannot be read; it says so and the log says why.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any, Final

from ..shipping.supabase import SupabaseError
from . import creator_data as cdata
from . import creator_frame as cf
from . import data, gift_money, gifts, link_report, service, workflow
from . import gift_data as gdata
from . import gift_result_data as rdata
from . import gift_service as gs
from .config import BRANDS, TEAM_TIMEZONE, gift_results_on
from .service import InputError
from .side_by_side import together

log = logging.getLogger(__name__)

MARGINS: Final = "gift_margins"
MISSING_SQL: Final = (
    f"The tables for gift results are not in the database yet: run {rdata.SQL_FILE} (after "
    "instagram_gift_go_live.sql and instagram_series_best_sellers.sql) in Supabase, then reload."
)
REPORT_DAYS_AT_MOST: Final = 366
NAMES_AT_MOST: Final = 200
Row = dict[str, Any]


# ------------------------------------------------------------------------------ the round's panel
def round_section(r: Mapping[str, Any], code: Mapping[str, Any] | None) -> Row | None:
    """The round's real gifts with their worth, link and Amazon sales, and its result. None while
    INSTAGRAM_GIFT_RESULTS is off; {state: no_table / unavailable} when it cannot be read."""
    if not gift_results_on():
        return None
    try:
        return {"state": "ok", **_round_gifts(r, code)}
    except SupabaseError as e:
        if rdata.not_set_up(e):
            return {"state": "no_table"}
        log.warning("Instagram: the gifts of round %s were not read (%s).", r["id"], e.state)
        return {"state": "unavailable"}


def _round_gifts(r: Mapping[str, Any], code: Mapping[str, Any] | None) -> Row:
    typed, orders, stored = together(
        lambda: rdata.typed_cost(r["id"]),
        lambda: gdata.live_orders_of_rounds([r["id"]]),
        lambda: data.settings(r["workspace_id"]),
    )
    ids = [o["id"] for o in orders]
    parcels, links, sold = together(
        lambda: gdata.parcels(ids), lambda: rdata.links(ids), lambda: rdata.link_totals(ids)
    )
    store = service._store_by_id(r["store_id"])
    by_order = {s["order_id"]: s for s in sold}
    lines = [
        _gift_line(o, [p for p in parcels if p["order_id"] == o["id"]], links, by_order, store)
        for o in orders
    ]
    counted = [o for o, line in zip(orders, lines, strict=True) if line["counts"]]
    cost = {**(typed or {}), "currency": store["currency"]}
    costs = [cost] if gift_money.typed_counts(cost, has_order=bool(counted)) else []
    result = gift_money.result_line(
        counted,
        costs,
        sold,
        code,
        tracked=bool(links or sold or r.get("discount_code") or code),
        cost_known=bool(counted or costs),
        left_percent=margins_of(stored).get(service._brand_of(r["store_id"])),
    )
    return {
        "gifts": lines,
        "typed_cents": cost.get("gift_cost_cents"),
        "same_gift": cost.get("gift_cost_same"),
        "ask_same_gift": bool(counted) and _must_ask(typed),
        "result": result,
    }


def _gift_line(
    order: Row, parcels: list[Row], links: Mapping[str, str], sold: Mapping[str, Row], store: Row
) -> Row:
    amazon = sold.get(order["id"])
    keys = ("clicks", "purchases", "units", "sales_cents", "last_day")
    return {
        "id": order["id"],
        "order_ref": order["order_ref"],
        "shown_state": gifts.shown_state(order, parcels),
        "sent_on": gift_money.sent_on(order, store["timezone"]).isoformat(),
        "counts": gift_money.counts(order, parcels),
        "currency": order.get("currency"),
        "fee_cents": order.get("fee_cents"),
        **gifts.worth(order),
        "link": links.get(order["id"]),
        "link_missing": link_missing(order, parcels, links),
        "amazon": {k: amazon[k] for k in keys} if amazon else None,
    }


def link_missing(order: Mapping[str, Any], parcels: list[Row], links: Mapping[str, str]) -> bool:
    """The gift has left Amazon and no link is saved, so its sales cannot be followed."""
    left = gift_money.counts(order, parcels) and any(gifts.has_left(p) for p in parcels)
    return left and order["id"] not in links


# ------------------------------------------------------------------------------- the gift's link
def save_link(order_id: str, body: Mapping[str, Any], by: str) -> Row:
    """Keep the gift's Amazon Attribution link; an empty one takes it away."""
    order = _real_gift(order_id)
    ref = order["order_ref"]
    if not str(body.get("url") or "").strip():
        rdata.drop_link(order["id"])
        history = gs.history(order, {"gift_order": ref, "amazon_link": "removed"}, by)
        return {"url": None, "history_written": history, **_named(order)}
    try:
        url = link_report.tagged_link(body.get("url"))
        rdata.save_link(
            {"order_id": order["id"], "url": url, "updated_by": by, "updated_at": data.now_iso()}
        )
    except InputError as e:
        raise InputError(f"{ref}: {e}") from None
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        raise InputError(
            f"{ref}: another gift already has this link. Make a link of its own in Amazon "
            f"Attribution and name it {ref}."
        ) from None
    history = gs.history(order, {"gift_order": ref, "amazon_link": "saved"}, by)
    return {"url": url, "history_written": history, **_named(order)}


def _real_gift(order_id: Any) -> Row:
    order = gdata.gift_order(service._id(order_id, "gift order"))
    if order is None or order["mode"] != "live":
        cf.missing("gift order", str(order_id))
    return order


def _named(order: Row) -> Row:
    return {"order_ref": order["order_ref"], "brand": service._brand_of(order["store_id"])}


# ------------------------------------------------------------------------------- the typed cost
def _must_ask(typed: Mapping[str, Any] | None) -> bool:
    """Whether the round has a typed gift cost nobody has explained yet."""
    has_cost = typed is not None and typed.get("gift_cost_cents") is not None
    return has_cost and (typed or {}).get("gift_cost_same") is None


def typed_cost_question(collab_id: str) -> int | None:
    """The typed cost the last check before sending asks about, in cents, or None: nothing to ask,
    or INSTAGRAM_GIFT_RESULTS is off."""
    if not gift_results_on():
        return None
    try:
        typed = rdata.typed_cost(collab_id)
    except SupabaseError as e:
        if not rdata.not_set_up(e):
            raise
        raise InputError(MISSING_SQL) from None
    return int(typed["gift_cost_cents"]) if typed and _must_ask(typed) else None


def with_typed_cost(choices: Row) -> Row:
    """The gift form's answer, with the typed cost its last check has to ask about."""
    asked = typed_cost_question(choices["round"]["id"])
    return choices if asked is None else {**choices, "ask_same_gift": True, "typed_cents": asked}


def keep_answer_before_sending(collab: Row, body: Mapping[str, Any], by: str) -> None:
    """Save the answer to "Is the typed cost this same gift?"; without one, nothing is sent."""
    if typed_cost_question(collab["id"]) is None:
        return
    if not isinstance(body.get("typed_cost_same"), bool):
        raise InputError(
            f"{gs.who(collab)} has a gift cost typed by hand. Say in the last check whether it is "
            "this same gift, then send."
        )
    _save_answer(collab, body["typed_cost_same"], by)


def answer_typed_cost(collab_id: str, body: Mapping[str, Any], by: str) -> Row:
    """Change on the round whether its typed cost is the same gift as its real order."""
    wanted = service._id(collab_id, "gift round")
    collab = gdata.collab_for_gift(wanted) or cf.missing("gift round", wanted)
    if not isinstance(body.get("same"), bool):
        raise InputError(f"{gs.who(collab)}: answer Yes or No.")
    if collab.get("gift_cost_cents") is None:
        raise InputError(f"{gs.who(collab)} has no gift cost typed by hand.")
    _save_answer(collab, body["same"], by)
    return {"collab_id": collab["id"], "brand": service._brand_of(collab["store_id"])}


def answer_to_forget(collab: Mapping[str, Any], values: Mapping[str, Any]) -> Row:
    """What else to save when a round's typed cost changes: the answer "it is the same gift" was
    about the old cost, so it is asked again. Nothing while the column is not there yet."""
    cost = values.get("gift_cost_cents", collab.get("gift_cost_cents"))
    if not gift_results_on() or cost == collab.get("gift_cost_cents"):
        return {}
    try:
        typed = rdata.typed_cost(collab["id"])
    except SupabaseError as e:
        if not rdata.not_set_up(e):
            raise
        log.info("Instagram: no typed-cost answer to forget; %s", MISSING_SQL)
        return {}
    return {"gift_cost_same": None} if (typed or {}).get("gift_cost_same") is not None else {}


def _save_answer(collab: Row, same: bool, by: str) -> None:
    values = {"gift_cost_same": same, "updated_by": by, "updated_at": data.now_iso()}
    if cdata.claim_collab(collab["id"], collab["version"], values) is None:
        raise cf.conflict(gs.who(collab), gdata.collab_for_gift(collab["id"]) or collab)
    change = {"gift_cost_same": same}
    data.add_history(collab["workspace_id"], "collab", collab["id"], change, by)


# ---------------------------------------------------------------------------- the weekly report
def reports_page(brand: str, page: int) -> Row:
    """The saved reports, latest first, and the names in them that hold no gift number."""
    stores = service._stores(brand)
    ids = [s["id"] for s in stores]
    found, names = together(
        lambda: rdata.reports(ids, page * service.PAGE_SIZE, service.PAGE_SIZE),
        lambda: rdata.names_by_hand(ids),
    )
    return {
        "reports": [_without_store(r) for r in found.rows],
        "total": found.total or 0,
        "page": page,
        "page_size": service.PAGE_SIZE,
        **_first_names(_names(names)),
    }


def _first_names(names: list[Row]) -> Row:
    return {"names": names[:NAMES_AT_MOST], "names_total": len(names)}


def _names(rows: list[Row]) -> list[Row]:
    """Each name once with its sales so far: those without a gift first, the most sales first."""
    linked = {r["order_id"] for r in rows if r["order_id"]}
    numbers = rdata.gift_numbers(sorted(linked))
    out: dict[tuple[str, str], Row] = {}
    for r in rows:
        line = out.setdefault(
            (r["store_id"], r["name"]),
            {"brand": service._brand_of(r["store_id"]), "name": r["name"], "gift": None}
            | {"purchases": 0, "sales_cents": 0},
        )
        line["gift"] = line["gift"] or numbers.get(r["order_id"] or "")
        line["purchases"] += int(r["purchases"])
        line["sales_cents"] += int(r["sales_cents"])
    return sorted(out.values(), key=lambda x: (x["gift"] is not None, -x["sales_cents"], x["name"]))


def _without_store(r: Row) -> Row:
    shown = {k: v for k, v in r.items() if k != "store_id"}
    return {**shown, "brand": service._brand_of(r["store_id"])}


def upload_report(
    brand: str, days: tuple[str, str], content: bytes, by: str, now: datetime
) -> Row:
    """Save Amazon's Attribution report for these days, whole or not at all."""
    store = _one_brand(brand)
    first, last = _period(days, now)
    read = link_report.read_report(content, first, last)
    numbers = sorted({r["gift"] for r in read["rows"] if r["gift"]})
    rows = link_report.by_gift(read["rows"], rdata.gift_ids(store["id"], numbers))
    clash = rdata.save_report(store["id"], first, last, rows, by)
    if clash:
        raise InputError(
            f"{first} to {last} overlaps the report already saved for {clash[0]} to {clash[1]}, so "
            "its sales would count twice; nothing was saved. Use the same days, or remove that "
            "report first."
        )
    return {
        "brand": brand,
        "first_day": first.isoformat(),
        "last_day": last.isoformat(),
        "names": len(rows),
        "matched": sum(1 for r in rows if r["order_id"]),
        "empty": read["empty"],
        "other_currency": read["other_currency"],
    }


def remove_report(brand: str, days: tuple[str, str], now: datetime) -> Row:
    """Remove one saved report, such as one uploaded with the wrong days."""
    store = _one_brand(brand)
    first, last = _period(days, now)
    if not rdata.drop_report(store["id"], first, last):
        cf.missing("report", f"{first} to {last}")
    return {"brand": brand, "first_day": first.isoformat(), "last_day": last.isoformat()}


def link_name(body: Mapping[str, Any]) -> Row:
    """Link a name of the reports to a gift by its number, or to none again (an empty number)."""
    brand, name = str(body.get("brand") or ""), str(body.get("name") or "")
    store = _one_brand(brand)
    number = str(body.get("gift") or "").strip().upper()
    order_id = rdata.gift_ids(store["id"], [number]).get(number) if _is_number(number) else None
    if number and order_id is None:
        raise InputError(f"{name}: no real gift of this brand has the number {number[:40]}.")
    if not name or not rdata.link_name(store["id"], name, order_id):
        cf.missing("name in the reports", name[:60])
    return {"brand": brand, "name": name, "gift": number or None}


def _is_number(text: str) -> bool:
    return link_report.GIFT_IN_NAME.fullmatch(text) is not None


def _one_brand(brand: str) -> Row:
    if brand not in BRANDS:
        raise InputError("Choose the report's brand: Ridhi or Cotton Print Club.")
    return data.store(brand)


def _period(days: tuple[str, str], now: datetime) -> tuple[date, date]:
    try:
        first, last = (date.fromisoformat(d) for d in days)
    except ValueError:
        raise InputError("Type the report's first and last day.") from None
    if last < first:
        raise InputError("The report's last day is before its first day.")
    if last > workflow.team_today(now, TEAM_TIMEZONE):
        raise InputError("The report's last day is in the future.")
    if (last - first).days >= REPORT_DAYS_AT_MOST:
        raise InputError("A report can hold at most one year.")
    return first, last


# -------------------------------------------------------------------- what is left of a sale (L3)
def margins_of(stored: Mapping[str, Any]) -> dict[str, int]:
    """What is left of each $100 sold after product cost and Amazon's fees, per brand; a brand the
    owner has given no figure for is not there."""
    value = (stored.get(MARGINS) or {}).get("value")
    given = value if isinstance(value, dict) else {}
    return {b: n for b, n in given.items() if b in BRANDS and _is_percent(n)}


def save_margins(body: Mapping[str, Any], by: str) -> Row:
    """Save the percentages: whole numbers from 0 to 100, or empty for a brand without one."""
    out: dict[str, int] = {}
    for brand in BRANDS:
        typed = body.get(brand)
        if typed in (None, ""):
            continue
        number = int(typed) if str(typed).isascii() and str(typed).isdigit() else None
        if not _is_percent(number):
            raise InputError("What is left of $100 is a whole number from 0 to 100, or empty.")
        out[brand] = int(number or 0)
    data.save_setting(data.store(BRANDS[0])["workspace_id"], MARGINS, out, by)
    return {"left_percent": out}


def _is_percent(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100

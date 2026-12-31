"""The CRO morning brief (owner request 2026-11-30): one short message a day that people read
without opening the app, for email or WhatsApp.

  1. Yesterday: visits, conversion against the same weekday's 4-week average, sales and orders.
  2. Needs a look: open alarms, and a checkout check (completed / reached checkout against the same
     weekday's average). A checkout that suddenly stops completing is usually something broken
     (payment app, shipping rates, a theme change), the "broken checkout alert" the CRO tools in
     the research lead with (Noibu, Fullstory 2026). Overdue actions too.
  3. Do today: the three open actions worth the most, with their owner.
  4. Did our fixes work: fixes whose measurement finished, with their verdict.

Pure functions; `service.morning_brief` gathers the figures. Plain text with *bold* (WhatsApp's
own bold), so the same text goes to email and WhatsApp.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

CHECKOUT_DROP = 20.0  # % drop in checkout completion against the weekday average that is flagged
MIN_CHECKOUTS = 20  # reached-checkout sessions yesterday before the checkout check is judged
VERDICT_WORDS = {
    "win": "worked",
    "better": "worked",
    "loss": "made it worse",
    "worse": "made it worse",
    "no_clear_result": "no clear change",
    "flat": "no clear change",
    "too_few": "too few visits to tell",
}


def checkout_check(rows: list[dict[str, Any]], today: date, weeks: int = 4) -> dict[str, Any]:
    """Yesterday's checkout completion (completed / reached checkout, %) against the average of the
    same weekday in the `weeks` before (pure). `flag` is True when it fell CHECKOUT_DROP % or more
    with at least MIN_CHECKOUTS checkouts."""
    by_day = {r["date"]: r for r in rows}
    y = today - timedelta(days=1)
    yr = by_day.get(y.isoformat()) or {}
    reached = int(yr.get("reached_checkout") or 0)
    rate = yr.get("checkout_completion_rate")
    past = [
        by_day[d]["checkout_completion_rate"]
        for d in ((y - timedelta(days=7 * w)).isoformat() for w in range(1, weeks + 1))
        if d in by_day
        and by_day[d].get("checkout_completion_rate") is not None
        and int(by_day[d].get("reached_checkout") or 0) >= MIN_CHECKOUTS
    ]
    avg = round(sum(past) / len(past), 1) if past else None
    drop = round((avg - rate) / avg * 100, 1) if avg and rate is not None else None
    return {
        "date": y.isoformat(),
        "reached": reached,
        "rate": rate,
        "average": avg,
        "drop_percent": drop,
        "flag": bool(drop is not None and drop >= CHECKOUT_DROP and reached >= MIN_CHECKOUTS),
    }


def _money(v: float | None) -> str:
    return "—" if v is None else f"${v:,.0f}"


def compose(
    *,
    store_name: str,
    today: date,
    cvr: dict[str, Any],
    sales: dict[str, float] | None,
    checkout: dict[str, Any],
    alerts: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    fixes: list[dict[str, Any]],
    app_url: str = "",
) -> dict[str, Any]:
    """The brief as sections and as one text (pure). `actions` are recommendations with status,
    owner, due_date and overdue; `fixes` are experiments linked to a recommendation."""
    y = today - timedelta(days=1)
    lines: list[str] = [f"*{store_name} · CRO brief · {today:%a %d %b}*", ""]

    # 1. yesterday
    y_cvr, base = cvr.get("yesterday_cvr"), cvr.get("baseline_cvr")
    drop = cvr.get("drop_percent")
    cvr_text = f"{y_cvr:.2f}%" if y_cvr is not None else "—"
    if drop is not None and base:  # the usual rate, not a % change of a rate (2026-11-30: clearer)
        cvr_text += f" (usual {y:%A}: {base:.2f}%)"
    orders = int(sales.get("orders") or 0) if sales else None
    revenue = (sales.get("gross", 0) - sales.get("discounts", 0)) if sales else None
    headline = (
        f"Yesterday: {cvr.get('yesterday_sessions') or 0:,} visits, conversion {cvr_text}, "
        f"{orders if orders is not None else '—'} orders, {_money(revenue)} sales."
    )
    lines += ["*Yesterday*", headline.removeprefix("Yesterday: "), ""]

    # 2. needs a look
    look: list[str] = []
    if checkout.get("flag"):
        look.append(
            f"Checkout completion fell to {checkout['rate']:.0f}% from a usual "
            f"{checkout['average']:.0f}% ({checkout['reached']:,} checkouts). Place a test order: "
            "payment, shipping rates and discount codes."
        )
    open_alerts = [a for a in alerts if not a.get("resolved_at")]
    look += [str(a.get("message") or "")[:220] for a in open_alerts[:3]]
    late = [a for a in actions if a.get("overdue")]
    if late:
        look.append(
            f"{len(late)} action{'s are' if len(late) > 1 else ' is'} overdue: "
            + "; ".join(
                f"{a['title'][:70]} ({a.get('owner') or 'no owner'}, due {a['due_date']})"
                for a in late[:3]
            )
        )
    if look:
        lines += ["*Needs a look*", *[f"• {x}" for x in look], ""]

    # 3. do today
    # no ideas and no parts of another card's problem here; an overdue one is named above
    todo = [
        a
        for a in actions
        if a.get("status") in ("open", "in_progress")
        and not a.get("part_of")
        and a.get("kind") != "playbook"
    ][:3]
    if todo:
        lines.append("*Do today*")
        for i, a in enumerate(todo, 1):
            money = f" · ≈ {_money(a['impact'])}" if a.get("impact") else ""
            who = f" · {a['owner']}" if a.get("owner") else " · no owner yet"
            lines.append(f"{i}. {a['title']}{money}{who}")
        lines.append("")

    # 4. fixes measured
    done = [
        f
        for f in fixes
        if (f.get("result") or {}).get("state") == "finished"
        and str(f.get("end_date") or "") >= (today - timedelta(days=7)).isoformat()
    ]
    if done:
        lines.append("*Did our fixes work*")
        for f in done[:3]:
            r = f.get("result") or {}
            word = VERDICT_WORDS.get(str(r.get("verdict")), str(r.get("verdict") or ""))
            change = (
                f" ({'+' if (r.get('change') or 0) > 0 else ''}{r.get('change')}"
                f"{'%' if r.get('change_unit') == '%' else ' pts'})"
                if r.get("change") is not None
                else ""
            )
            lines.append(f"• {str(f.get('name') or '').removeprefix('Fix: ')[:80]}: {word}{change}")
        lines.append("")
    if app_url:
        lines.append(f"Open the action plan: {app_url}")
    text = "\n".join(lines).strip()
    needs = bool(look)
    return {
        "date": today.isoformat(),
        "subject": f"{store_name} CRO brief {today:%d %b}" + (" · needs a look" if needs else ""),
        "headline": headline,
        "needs_a_look": look,
        "checkout": checkout,
        "do_today": [
            {k: a.get(k) for k in ("key", "title", "impact", "owner", "due_date")} for a in todo
        ],
        "text": text,
    }

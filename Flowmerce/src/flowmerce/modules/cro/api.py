"""CRO routes, mounted under /api/cro. Every route checks the `view` permission like the rest of
Flowmerce; every change (rules, settings, change log, manual sync) is written to the shared audit
log.

Errors the page can explain come back with a `code`:
  400 bad_request (a value that cannot be used), 404 not_found,
  503 not_configured / schema_missing / permission_denied / connection_failed (Supabase),
  503 reports_access_missing / query_error / shopify_error (Shopify analytics).
`brand` is 'ridhi' or 'cpc' on every route.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Request

from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    ai_advice,
    alarms,
    company,
    competitor_speed,
    competitors,
    data,
    goals,
    homepage_claude,
    homepage_ideas,
    homepage_offers,
    interest,
    page_changes,
    scheduler,
    service,
    sync,
)
from .benchmarks import BENCHMARKS
from .config import (
    NEW_DB_SCHEMA,
    checkout_why_on,
    competitors_on,
    cro_client,
    cro_schema,
    store_for,
)
from .shopify import AnalyticsError

cro = APIRouter(prefix="/api/cro")

# One shared JSON-body marker for the write routes (FastAPI reads the request body into it).
_BODY: Any = Body(default={})
_SUPABASE_STATUS = {
    "not_configured": 503,
    "schema_missing": 503,
    "permission_denied": 503,
    "connection_failed": 503,
    "bad_request": 400,
    "not_found": 404,
    "conflict": 409,
}


def _row_id(value: str) -> int | str:
    """A row id from the path: a number in schema `cro`, a uuid (kept as text) in the new
    database. Ids that fit neither are refused as "not found" by the data layer."""
    return int(value) if value.isdigit() else value


def _call[T](fn: Callable[[], T]) -> T:
    """Run a service call and turn its known failures into explained HTTP errors."""
    try:
        return fn()
    except service.InputError as e:
        raise HttpError(400, str(e), "bad_request") from None
    except AnalyticsError as e:
        raise HttpError(503, e.message, e.state) from None
    except SupabaseError as e:
        message = e.message
        if e.state == "schema_missing" and cro_schema() == NEW_DB_SCHEMA:
            message = (
                "A CRO table is missing in the new database (schema `flowmerce`). Run the files "
                "in new-database-sql/ first."
            )
        elif e.state == "schema_missing" and "db/central/" not in message:  # keep a named file
            message = (
                "The CRO tables are missing, or the `cro` schema is not exposed in Supabase "
                "(Project Settings -> Data API -> Exposed schemas). Run db/central/112, 113 "
                "and 114 first."
            )
        raise HttpError(_SUPABASE_STATUS.get(e.state, 502), message, e.state) from None


def _int(v: str, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(v)))
    except TypeError, ValueError:
        return default


def _who(user: dict[str, Any]) -> str:
    return str(user.get("email") or user.get("name") or "team")


# ------------------------------------------------------------------------------------------ reports
def _rq(request: Request, last: int | None = None, today: bool = True) -> service.RangeQuery:
    """The range a report asks for: `from`/`to` (YYYY-MM-DD) and `compare` (with `cfrom`, the
    first day of a custom comparison), or the older `period` / `days` parameters when no range is
    given."""
    q = request.query_params
    days = q.get("days") or ""
    return service.RangeQuery(
        frm=(q.get("from") or "")[:10] or None,
        to=(q.get("to") or "")[:10] or None,
        compare=(q.get("compare") or "")[:20],
        compare_from=(q.get("cfrom") or "")[:10] or None,
        period=(q.get("period") or "yesterday")[:20],
        last=_int(days, last or 0, 1, 366) if (days or last) else None,
        last_includes_today=today,
    )


@cro.get("/overview")
def overview(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """KPI cards for a range (or period) against its comparison."""
    require_perm(request, "view")
    return _call(lambda: service.overview(brand, _rq(request)))


@cro.get("/sales-breakdown")
def sales_breakdown(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Gross to total sales."""
    require_perm(request, "view")
    return _call(lambda: service.sales_breakdown(brand, _rq(request)))


@cro.get("/sales-trend")
def sales_trend(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Daily orders and sales against the comparison period (default: last 14 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.sales_trend(brand, _rq(request, 14, today=False)))


@cro.get("/order-health")
def order_health(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Paid / refunded / cancelled / pending orders (default: last 30 days)."""
    require_perm(request, "view")
    return _call(lambda: service.order_health(brand, _rq(request, 30)))


@cro.get("/products")
def products(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Product performance (default: last 30 days)."""
    require_perm(request, "view")
    return _call(lambda: service.products(brand, _rq(request, 30)))


@cro.get("/product-insights")
def product_insights(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Products tab: sales, refunds, GA4 views, groups, price bands, bought together (default: last
    28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.product_insights(brand, _rq(request, 28, today=False)))


@cro.get("/discount-codes")
def discount_codes(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Orders with vs without a discount code, and per code (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.discount_codes(brand, _rq(request, 28, today=False)))


@cro.get("/customers")
def customers(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """New vs returning customers and the path to a first purchase (default: last 28 complete
    days)."""
    require_perm(request, "view")
    return _call(lambda: service.customers(brand, _rq(request, 28, today=False)))


@cro.get("/conversion")
def conversion_trend(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Daily sessions, funnel and conversion rate (default: last 7 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.conversion_trend(brand, _rq(request, 7, today=False)))


@cro.get("/funnel")
def funnel(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Yesterday's funnel."""
    require_perm(request, "view")
    return _call(lambda: service.funnel(brand))


@cro.get("/segments")
def segments(request: Request, brand: str = "ridhi", dimension: str = "device") -> dict[str, Any]:
    """Device or channel split (default: last 7 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.segments(brand, dimension[:20], _rq(request, 7, today=False)))


@cro.get("/landing-pages")
def landing_pages(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Landing pages, page types and bounce (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_pages(brand, _rq(request, 28, today=False)))


@cro.get("/landing-bounce")
def landing_bounce(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The Overview's landing page bounce card (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_bounce(brand, _rq(request, 28, today=False)))


@cro.get("/journey-seen")
def journey_seen(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The Overview journey's Impressions step (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.journey_seen(brand, _rq(request, 28, today=False)))


@cro.get("/landing-compare")
def landing_compare(request: Request, brand: str = "ridhi", mode: str = "week") -> dict[str, Any]:
    """Every landing page week on week (mode=week) or month on month (mode=month)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_compare(brand, mode[:10]))


@cro.get("/landing-funnel")
def landing_funnel(request: Request, brand: str = "ridhi", mode: str = "week") -> dict[str, Any]:
    """Every landing page's funnel week on week (mode=week) or month on month (mode=month)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_funnel(brand, mode[:10]))


@cro.get("/landing-daily")
def landing_daily(
    request: Request, brand: str = "ridhi", paths: str = "", days: str = "60"
) -> dict[str, Any]:
    """Landing pages side by side, day by day (paths comma-separated; empty = the busiest 8)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_daily(brand, paths[:6000], _int(days, 60, 7, 60)))


@cro.get("/page-attention")
def page_attention(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Clarity's stored figures per landing page and device over the picked days, busiest first
    (default: the last week against the week before)."""
    require_perm(request, "view")
    return _call(lambda: service.page_attention(brand, _rq(request, 7, today=False)))


@cro.get("/journey")
def visitor_journey(request: Request, brand: str = "ridhi", part: str = "") -> dict[str, Any]:
    """The visitor journey of the picked days (default: the last 28 complete days): Shopify's
    visits, cart to order and times, with GA4's product step when the daily read has these days
    stored; `part=before` answers for the days compared with."""
    require_perm(request, "view")
    rq = _rq(request, 28, today=False)
    return _call(lambda: service.visitor_journey(brand, rq, compared=part == "before"))


@cro.get("/journey/product")
def journey_product(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The visitor journey's GA4 step ("viewed a product") for the picked days and the days compared
    with; asked apart, as GA4 can take half a minute."""
    require_perm(request, "view")
    return _call(lambda: service.journey_product(brand, _rq(request, 28, today=False)))


@cro.get("/homepage-ideas")
def homepage_view(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Our homepage and the watched brands' homepages as last read (once a week), with what changed
    and our homepage's GA4 and Clarity figures; stored answers only."""
    require_perm(request, "view")
    _known(brand)
    return homepage_ideas.for_tab(brand)


@cro.get("/interest")
def interest_view(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Customer interest: what shoppers look at, want, buy and search for, by category, tablecloth
    shape, edge, colour and print, the last four whole weeks against the four before (read once a
    week; stored answers only)."""
    require_perm(request, "view")
    _known(brand)
    return interest.for_tab(brand)


@cro.get("/page-clicks")
def page_clicks_view(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Page clicks: product pages' add-to-carts per view against their category, and listing
    pages' product pages opened per 100 views, for the picked days (default: the last 28 days GA4
    has finished, read about once a day per store, then kept in memory), with each page the team
    marked as changed, before and after (page_changes)."""
    require_perm(request, "view")
    _known(brand)
    return _call(lambda: service.page_clicks_tab(brand, _rq(request)))


@cro.get("/page-clicks/before")
def page_clicks_before(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Page clicks > Compare to: the same rates, without verdicts, for the days compared with."""
    require_perm(request, "view")
    _known(brand)
    return _call(lambda: service.page_clicks_before(brand, _rq(request)))


@cro.get("/page-clicks/weeks")
def page_clicks_weeks(request: Request, brand: str = "ridhi", page: str = "") -> dict[str, Any]:
    """Page clicks > Week by week: one page's last 13 weeks, with the shop's own figure (read only
    when a person opens it)."""
    require_perm(request, "view")
    _known(brand)
    try:
        return page_changes.weeks(brand, page)
    except ValueError as e:
        raise HttpError(400, str(e), "bad_request") from None


@cro.post("/homepage-ideas/mark")
def homepage_idea_mark(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """The team's mark on one homepage idea: "We did this" (with the day it went live; also a
    change-log line and a 14-day check in Experiments), "Not for us", or undo."""
    user = require_perm(request, "view")
    _known(brand)
    body = body or {}
    try:
        got = _call(lambda: homepage_ideas.mark(brand, body, _who(user), datetime.now(UTC)))
    except homepage_ideas.MarkError as e:
        raise HttpError(400, str(e), "bad_request") from None
    what = {"done": "we did this", "not_for_us": "not for us", "undone": "mark undone"}
    audit(
        user,
        "cro.homepage_idea_mark",
        "cro_homepage_idea",
        None,
        brand,
        f"CRO: homepage idea '{got['key']}' marked {what.get(str(body.get('state')), '?')}",
    )
    return got


@cro.post("/homepage-ideas/check")
def homepage_check_now(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """ "Check again now": our own homepage read at once (one public page, usually a few seconds; at
    most once a minute per store) and saved for the page. Costs nothing."""
    user = require_perm(request, "view")
    _known(brand)
    try:
        got = _call(lambda: homepage_ideas.check_now(brand, datetime.now(UTC)))
    except homepage_ideas.CheckError as e:
        raise HttpError(400, str(e), "bad_request") from None
    audit(
        user,
        "cro.homepage_check",
        "cro_homepage_read",
        None,
        brand,
        "CRO: checked our homepage again",
    )
    return got


@cro.post("/homepage-ideas/make")
def homepage_ideas_make(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """"Make new ideas": Claude's homepage ideas made now, in the background (at most once a day
    per store; refused before anything is spent when it cannot run)."""
    user = require_perm(request, "view")
    _known(brand)
    try:
        got = _call(lambda: homepage_claude.start(brand, _who(user), datetime.now(UTC)))
    except homepage_claude.IdeasError as e:
        raise HttpError(400, str(e), "bad_request") from None
    audit(
        user,
        "cro.homepage_ideas_make",
        "cro_homepage_idea",
        None,
        brand,
        "CRO: asked Claude for new homepage ideas",
    )
    return got


@cro.get("/homepage-ideas/make")
def homepage_ideas_making(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Whether new homepage ideas are still being made (asked every few seconds after the button,
    only while they are)."""
    require_perm(request, "view")
    _known(brand)
    return {"running": homepage_claude.running(brand)}


@cro.get("/homepage-offers")
def homepage_offers_view(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The offers calendar: what each homepage offered in the last 12 weeks, from stored reads
    only. Asked for only when the calendar card is opened."""
    require_perm(request, "view")
    _known(brand)
    return homepage_offers.calendar(brand)


@cro.get("/homepage-sites/suggest")
def homepage_sites_suggest(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The direct competitors with a website, from CRO > Competitors' list, for the "Brands we
    watch" editor. Asked for only when the team presses "From the competitor list"."""
    require_perm(request, "view")
    _known(brand)
    return _call(lambda: homepage_ideas.suggested_sites(brand))


@cro.put("/homepage-sites")
def set_homepage_sites(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Save the brands watched for a store (websites, at most 12; an empty list watches none)."""
    user = require_perm(request, "view")
    _known(brand)
    result = homepage_ideas.save_sites(brand, (body or {}).get("sites"), _who(user))
    audit(
        user,
        "cro.homepage_sites",
        "cro_store",
        None,
        brand,
        f"CRO: brands watched on Homepage ideas set to {', '.join(result['sites']) or 'none'}",
    )
    return result


@cro.get("/landing-page")
def landing_page(request: Request, brand: str = "ridhi", path: str = "") -> dict[str, Any]:
    """One landing page's deep dive (the last 60 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_page(brand, path[:500]))


@cro.get("/landing-grids")
def landing_grids(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Top landing pages x traffic source and page types x device (default: last 28 days)."""
    require_perm(request, "view")
    return _call(lambda: service.landing_grids(brand, _rq(request, 28, today=False)))


@cro.get("/drop-points")
def drop_points(
    request: Request, brand: str = "ridhi", device: str = "all", offset: str = "0"
) -> dict[str, Any]:
    """The Drop points funnel: the store's steps and GRID_ROWS landing pages from `offset`, worst
    first, against our usual (or the days `compare` asks for) and last year (default: yesterday)."""
    require_perm(request, "view")
    rq = _rq(request)
    at = _int(offset, 0, 0, 100_000)
    return _call(lambda: service.drop_points_page(brand, rq, device[:10], at))


@cro.get("/drop-points/why")
def drop_point_why(
    request: Request, path: str, brand: str = "ridhi", device: str = "all"
) -> dict[str, Any]:
    """The Why of one landing page: verdict, votes, money at stake, likely cause and its mobile
    speed. Asked only when a page's card is opened."""
    require_perm(request, "view")
    rq = _rq(request)
    return _call(lambda: service.drop_point_why(brand, rq, device[:10], path[:2000]))


@cro.get("/traffic-changes")
def traffic_changes(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Device and channel changes with the top movers (default: last 7 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.traffic_changes(brand, _rq(request, 7, today=False)))


@cro.get("/geo")
def geo(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Conversion by country and US state (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.geo(brand, _rq(request, 28, today=False)))


@cro.get("/site-health")
def site_health(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Page speed and site search (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.site_health(brand, _rq(request, 28, today=False)))


@cro.get("/overview-trends")
def overview_trends(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Average order value by day and sales by channel (default: last 28 complete days)."""
    require_perm(request, "view")
    return _call(lambda: service.overview_trends(brand, _rq(request, 28, today=False)))


@cro.get("/checkout-extras")
def checkout_extras(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Payment methods, order values and items per order (default: last 28 days)."""
    require_perm(request, "view")
    return _call(lambda: service.checkout_extras(brand, _rq(request, 28)))


@cro.get("/checkout-why")
def checkout_why(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Why checkouts are left (CRO_CHECKOUT_WHY; default: the last 28 complete days, at most 30)."""
    require_perm(request, "view")
    if not checkout_why_on():
        raise HttpError(
            404, "Why checkouts are left is switched off (CRO_CHECKOUT_WHY).", "switched_off"
        )
    return _call(lambda: service.checkout_why_card(brand, _rq(request, 28, today=False)))


@cro.get("/checkout-why/payments")
def checkout_why_payments(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Why payments fail: the last 30 complete days' failed tries by reason (CRO_CHECKOUT_WHY;
    read at most once per store day, about 24 s the first time for Ridhi)."""
    require_perm(request, "view")
    if not checkout_why_on():
        raise HttpError(
            404, "Why checkouts are left is switched off (CRO_CHECKOUT_WHY).", "switched_off"
        )
    return _call(lambda: service.checkout_payment_reasons(brand))


@cro.get("/buy-heatmap")
def buy_heatmap(request: Request, brand: str = "ridhi", days: str = "28") -> dict[str, Any]:
    """Conversion by weekday x hour over the last `days` (7-56) complete days."""
    require_perm(request, "view")
    return _call(lambda: service.buy_heatmap(brand, _int(days, 28, 7, 56)))


@cro.get("/home")
def home(request: Request, brand: str = "") -> dict[str, Any]:
    """Sales summary for Home (both stores when no brand). Never fails for data reasons."""
    require_perm(request, "view")
    return _call(lambda: service.home(brand or None))


@cro.get("/home-period")
def home_period(request: Request, brand: str = "", period: str = "") -> dict[str, Any]:
    """Home's dashboard for one store, or both stores added together (no brand), for a period
    (today, yesterday, 7d, 30d or mtd; default yesterday) against the period before."""
    require_perm(request, "view")
    frm = (request.query_params.get("from") or "")[:10] or None
    to = (request.query_params.get("to") or "")[:10] or None
    return _call(lambda: company.home_period(brand or None, period[:10] or None, frm, to))


@cro.get("/home-strip")
def home_strip(request: Request, brand: str = "", unit: str = "") -> dict[str, Any]:
    """Home's strip: one store's days, or both stores added (no brand), for the last 14 days, 13
    weeks or 12 months (unit day, week or month) ending today."""
    require_perm(request, "view")
    return _call(lambda: company.home_strip(brand or None, unit[:10] or None))


@cro.get("/recommendations")
def recommendations(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Rule-based recommendations."""
    require_perm(request, "view")
    return _call(lambda: service.recommendation_list(brand))


@cro.get("/ads-landing")
def ads_landing(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Meta ad spend per landing page joined with how each page converts in Shopify."""
    require_perm(request, "view")
    return _call(lambda: service.ads_landing_report(brand))


@cro.get("/brief")
def brief(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The morning brief: yesterday, what needs a look, today's actions (text for email or
    WhatsApp)."""
    require_perm(request, "view")
    return _call(lambda: service.morning_brief(brand))


def _known(brand: str) -> None:
    try:
        store_for(brand)
    except ValueError as e:
        raise HttpError(400, str(e), "bad_request") from None


@cro.get("/goal")
def goal(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The store's monthly revenue goal (0 = none)."""
    require_perm(request, "view")
    _known(brand)
    return goals.goal(brand)


@cro.get("/decisions")
def decisions_part(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """What to do now, decided from the store's own figures (CRO_DECISIONS; {"on": false} when
    off). Part of the Action plan's one request."""
    require_perm(request, "view")
    return _call(lambda: service.decisions_part(brand))


@cro.get("/action-history")
def action_history(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """What the team marked fixed or ignored on the Action plan, newest first."""
    require_perm(request, "view")
    return _call(lambda: service.action_history(brand))


@cro.get("/goal-pace")
def goal_pace(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """This week's and this month's pace against the monthly goal (CRO_GOAL_PACE; {"on": false}
    when off)."""
    require_perm(request, "view")
    return _call(lambda: service.goal_pace_page(brand))


@cro.put("/goal")
def set_goal(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Set or clear (0) the store's monthly revenue goal."""
    user = require_perm(request, "view")
    _known(brand)
    return goals.set_goal(brand, body or {}, user)


@cro.get("/ai-advice")
def ai_advice_state(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Claude's latest action plan for the store, and whether a new one is being made."""
    require_perm(request, "view")
    _known(brand)
    return ai_advice.state(brand)


@cro.post("/ai-advice")
def ai_advice_start(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Ask Claude for a new action plan (within the shared daily Claude limit). `auto: true` asks
    only once a day."""
    user = require_perm(request, "view")
    _known(brand)
    auto = bool((body or {}).get("auto"))
    st = ai_advice.start(brand, _who(user), auto=auto)
    if not auto:
        audit(user, "cro.ai_advice", "cro_store", None, brand, "Asked Claude for a CRO action plan")
    return st


@cro.get("/store-notes")
def store_notes(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The team's notes about the store that Claude reads with the figures."""
    require_perm(request, "view")
    _known(brand)
    return ai_advice.notes(brand)


@cro.put("/store-notes")
def set_store_notes(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Save or clear (empty text) the team's notes about the store."""
    user = require_perm(request, "view")
    _known(brand)
    result = ai_advice.set_notes(brand, (body or {}).get("text"), _who(user))
    audit(
        user,
        "cro.store_notes",
        "cro_store",
        None,
        brand,
        f"CRO: {'saved' if result['text'] else 'cleared'} the store notes for Claude",
    )
    return result


@cro.get("/benchmarks")
def benchmarks(request: Request) -> dict[str, Any]:
    """Industry reference figures."""
    require_perm(request, "view")
    return {"benchmarks": BENCHMARKS}


# ------------------------------------------------------------------------------------------ alarms
@cro.get("/alarms")
def alarm_rules(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Alarm rules with their open alert."""
    require_perm(request, "view")
    return _call(lambda: service.alarm_list(brand))


@cro.post("/alarms")
def create_alarm(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Add an alarm rule."""
    user = require_perm(request, "view")
    rule = _call(lambda: service.create_rule(brand, body, _who(user)))
    audit(
        user,
        "cro.alarm_create",
        "cro_alarm_rule",
        rule.get("id"),
        brand,
        summary=f"CRO: added alarm '{rule.get('title')}'",
        details={"kind": rule.get("kind")},
    )
    return rule


@cro.patch("/alarms/{rule_id}")
def update_alarm(
    request: Request, rule_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Change an alarm rule."""
    user = require_perm(request, "view")
    rule = _call(lambda: service.update_rule(brand, _row_id(rule_id), body, _who(user)))
    if rule is None:
        raise HttpError(404, "No such alarm rule for this store.", "not_found")
    audit(
        user,
        "cro.alarm_update",
        "cro_alarm_rule",
        rule_id,
        brand,
        summary=f"CRO: changed alarm '{rule.get('title')}'",
        details={"fields": sorted(body)},
    )
    return rule


@cro.get("/alerts")
def alerts(request: Request, brand: str = "ridhi", limit: str = "50") -> dict[str, Any]:
    """Recent alerts."""
    require_perm(request, "view")
    return _call(lambda: service.alert_list(brand, _int(limit, 50, 1, 500)))


# ------------------------------------------------------------------------------------------
# settings and sync
@cro.get("/settings")
def get_settings(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Per-store settings and data source state."""
    require_perm(request, "view")
    return _call(lambda: service.settings(brand))


@cro.patch("/settings")
def set_settings(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Switch alarms on or off, and/or save the free-shipping amount."""
    user = require_perm(request, "view")
    result = _call(lambda: service.set_settings(brand, body, _who(user)))
    parts = []
    if "alarms_enabled" in body:
        parts.append(f"alarms {'on' if result['alarms_enabled'] else 'off'}")
    if "free_shipping_threshold" in body:
        parts.append(f"free shipping from {result['free_shipping_threshold'] or 'not set'}")
    audit(
        user,
        "cro.settings",
        "cro_store_settings",
        result["store"],
        brand,
        summary="CRO: " + ", ".join(parts),
    )
    return result


@cro.post("/sync")
def sync_now(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Copy new Shopify orders for this store now, then check its alarms."""
    user = require_perm(request, "view")
    try:
        store = store_for(brand)
    except ValueError as e:
        raise HttpError(400, str(e), "bad_request") from None
    result = _call(lambda: sync.sync_store(store))
    if result["state"] == "ok":
        _call(lambda: data.snapshot(store, force=True))
        result["alarms"] = _call(lambda: alarms.check_store(store, service.today_for(store)))
    audit(
        user,
        "cro.sync" if result["state"] == "ok" else "cro.sync_failed",
        "cro_sync",
        store,
        brand,
        summary=f"CRO: order sync {result['state']}",
        details={k: v for k, v in result.items() if k != "alarms"},
    )
    return result


@cro.get("/status")
def status(request: Request) -> dict[str, Any]:
    """The background job's last round."""
    require_perm(request, "view")
    return {"last_run": scheduler.last_run}


# ------------------------------------------------------------------------------------------ change
# log
@cro.get("/change-log")
def change_log(request: Request, brand: str = "ridhi", days: str = "90") -> dict[str, Any]:
    """Store changes recorded by the team."""
    require_perm(request, "view")
    return _call(lambda: service.change_log(brand, _int(days, 90, 1, 730)))


@cro.post("/change-log")
def add_change(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Record a store change."""
    user = require_perm(request, "view")
    entry = _call(lambda: service.add_change(brand, body, _who(user)))
    audit(
        user,
        "cro.change_log_add",
        "cro_change_log",
        entry.get("id"),
        brand,
        summary=f"CRO: logged a {entry.get('area')} change for {entry.get('entry_date')}",
    )
    return entry


@cro.delete("/change-log/{entry_id}")
def delete_change(request: Request, entry_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Remove a change-log entry."""
    user = require_perm(request, "view")
    if not _call(lambda: service.delete_change(brand, _row_id(entry_id))):
        raise HttpError(404, "No such change-log entry for this store.", "not_found")
    audit(
        user,
        "cro.change_log_delete",
        "cro_change_log",
        entry_id,
        brand,
        summary="CRO: removed a change-log entry",
    )
    return {"deleted": _row_id(entry_id)}


# ------------------------------------------------------------------------------------------
# recommendation status and experiments (db/central/114)
@cro.post("/recommendations/status")
def set_rec_status(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Save the team's status (open / in_progress / done / ignored) for one recommendation; an
    ignored one with its `reason` and `note`."""
    user = require_perm(request, "view")
    result = _call(lambda: service.set_rec_status(brand, body, _who(user)))
    audit(
        user,
        "cro.recommendation_status",
        "cro_recommendation",
        result["key"],
        brand,
        summary=f"CRO: marked '{result['key']}' {result['status'].replace('_', ' ')}",
    )
    return result


@cro.post("/recommendations/owner")
def set_rec_owner(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Save who does one recommendation and by when (db/central/122)."""
    user = require_perm(request, "view")
    result = _call(lambda: service.set_rec_owner(brand, body, _who(user)))
    audit(
        user,
        "cro.recommendation_owner",
        "cro_recommendation",
        result["key"],
        brand,
        summary=f"CRO: '{result['key']}' owner {result['owner'] or '-'}, due "
        f"{result['due_date'] or '-'}",
    )
    return result


# ------------------------------------------------------------------------------------------
# team tasks (CRO_TEAM_TASKS, new-database-sql/team_tasks.sql; cro/tasks.py)
@cro.get("/tasks")
def team_tasks(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The Team tasks page: tasks of one brand or 'all', and the team list, in one answer."""
    require_perm(request, "view")
    return _call(lambda: service.team_board(brand))


@cro.post("/tasks")
def assign_task(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Give an Action plan card to someone (role, person, due date); again = change it."""
    user = require_perm(request, "view")
    task = _call(lambda: service.assign_task(brand, body, _who(user)))
    audit(
        user,
        "cro.task_assign",
        "team_task",
        task["source_key"],
        brand,
        summary=f"CRO: '{task['title']}' to {task['role_label']} {task.get('person') or ''}".strip()
        + f", due {task.get('due_date') or '-'}",
    )
    return task


@cro.post("/tasks/status")
def set_task_status(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Move a task to To do, Doing or Done (Done writes the Change log line and starts the
    before/after check once)."""
    user = require_perm(request, "view")
    key = str(body.get("key") or "").strip()
    if not 1 <= len(key) <= 300:
        raise HttpError(400, "Give the Action plan card's key.", "bad_request")
    task = _call(lambda: service.set_task_status(brand, key, body, _who(user)))
    audit(
        user,
        "cro.task_status",
        "team_task",
        key,
        brand,
        summary=f"CRO: '{task['title']}' marked {task['status']}",
    )
    return task


@cro.put("/team")
def set_team(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Save the team list the Assign box offers (first names and roles)."""
    user = require_perm(request, "view")
    result = _call(lambda: service.set_team(brand, body, _who(user)))
    audit(user, "cro.team", "team_person", None, brand, summary="CRO: changed the team list")
    return result


@cro.get("/experiments")
def experiment_list(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Every experiment with its result from Shopify."""
    require_perm(request, "view")
    return _call(lambda: service.experiment_list(brand))


@cro.post("/experiments")
def add_experiment(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Log a new experiment."""
    user = require_perm(request, "view")
    exp = _call(lambda: service.save_experiment(brand, body, _who(user)))
    audit(
        user,
        "cro.experiment_add",
        "cro_experiment",
        exp.get("id"),
        brand,
        summary=f"CRO: logged experiment '{exp.get('name')}'",
    )
    return exp


@cro.patch("/experiments/{exp_id}")
def update_experiment(
    request: Request, exp_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Change an experiment."""
    user = require_perm(request, "view")
    exp = _call(lambda: service.save_experiment(brand, body, _who(user), _row_id(exp_id)))
    audit(
        user,
        "cro.experiment_update",
        "cro_experiment",
        exp_id,
        brand,
        summary=f"CRO: changed experiment '{exp.get('name')}'",
    )
    return exp


@cro.delete("/experiments/{exp_id}")
def delete_experiment(request: Request, exp_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Remove an experiment."""
    user = require_perm(request, "view")
    if not _call(lambda: service.delete_experiment(brand, _row_id(exp_id))):
        raise HttpError(404, "No such experiment for this store.", "not_found")
    audit(
        user,
        "cro.experiment_delete",
        "cro_experiment",
        exp_id,
        brand,
        summary="CRO: removed an experiment",
    )
    return {"deleted": _row_id(exp_id)}


# ------------------------------------------------------------------------------------------
# competitors (CRO_COMPETITORS, new-database-sql/competitors.sql; cro/competitors.py,
# cro/competitor_speed.py)
def _competitors_on() -> None:
    if not competitors_on():
        raise HttpError(
            404, "Competitors are switched off (CRO_COMPETITORS).", "switched_off"
        )


def _listed[T](fn: Callable[[], T]) -> T:
    """A competitor call: a value that cannot be used is a 400 naming the brand."""
    try:
        return _call(fn)
    except competitors.CompetitorError as e:
        raise HttpError(400, str(e), "bad_request") from None


@cro.get("/competitors")
def competitor_speed_view(request: Request, brand: str = "all") -> dict[str, Any]:
    """CRO > Competitors in one answer: our store(s) and the competitors compared on speed."""
    require_perm(request, "view")
    _competitors_on()
    if brand != "all":
        _known(brand)
    return _call(lambda: competitor_speed.speed_view(brand, datetime.now(UTC)))


@cro.get("/competitors/list")
def competitor_list(request: Request) -> dict[str, Any]:
    """The whole competitor list and its groups, for the Edit list drawer (loaded when opened)."""
    require_perm(request, "view")
    _competitors_on()
    rows = _call(lambda: competitors.competitor_list(cro_client()))
    return {"competitors": rows, "groups": competitors.GROUPS}


@cro.post("/competitors")
def add_competitor(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:  # noqa: B008
    """Put a brand on the list."""
    user = require_perm(request, "view")
    _competitors_on()
    row = _listed(lambda: competitors.add(body, _who(user), cro_client(), datetime.now(UTC)))
    audit(user, "cro.competitor_add", "competitor", row.get("id"), "",
          summary=f"Competitors: added {row.get('name')}")
    return row


@cro.patch("/competitors/{competitor_id}")
def change_competitor(
    request: Request, competitor_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Change one brand (website, group, kind, which brand it competes with, speed, tracking)."""
    user = require_perm(request, "view")
    _competitors_on()
    row = _listed(
        lambda: competitors.change(competitor_id, body, _who(user), cro_client(), datetime.now(UTC))
    )
    audit(user, "cro.competitor_change", "competitor", competitor_id, "",
          summary=f"Competitors: changed {row.get('name')} ({', '.join(sorted(body))})")
    return row

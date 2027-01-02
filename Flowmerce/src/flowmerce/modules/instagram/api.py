"""Instagram routes, mounted under /api/instagram (plan: docs/plans/instagram-calendar.md).

Each page opening is one GET; each save is one POST or PATCH that answers with the fresh record,
so the page needs no second read. Who may do what: the section lock in seo/section_access.py
(Hidden / View only / Full for the "instagram" section) refuses every change from View only before
a route runs; each route also checks the `view` permission like the rest of Flowmerce. Every save
leaves a line in the shared audit log and in ig_history.

Errors the page can explain come back with a `code`: 400 bad_request, 404 not_found (also while
INSTAGRAM_CALENDAR is off), 409 conflict (someone else saved first), 503 schema_missing (run
new-database-sql/instagram_calendar.sql).

Part 2, Creators and Collaborations (docs/plans/instagram-creators.md), lives under
/api/instagram/creator-work/ behind INSTAGRAM_CREATOR_WORK (404 while it is off); its missing tables
name instagram_creator_work.sql. Audit lines name a creator by id and the fields changed, never by
handle or email, because Forget cannot reach the shared audit log.
Part 3 phase A, Sales (docs/plans/instagram-sales-and-creator-finder.md), is /api/instagram/sales
behind INSTAGRAM_SALES (404 while it is off). It only reads; missing views come back inside the
answer (available false), so the page shows a Notice. Money is emptied on the server for anyone
without Full access to Instagram or Home (owner's decision 5).
Gift orders (docs/plans/instagram-gift-orders.md, instagram-gift-go-live.md) live under
/api/instagram/gift-orders behind INSTAGRAM_GIFT_ORDERS (404 while it is off). Asking Amazon needs
INSTAGRAM_GIFT_AMAZON too, and sending a real gift INSTAGRAM_GIFT_SEND. Making, asking for speeds,
sending, making an address link and cancelling are changes, so View only is refused by the section
lock. A creator's received address is given only to a person who may change Instagram.
The body carries a delivery address and a packing-slip note: neither is ever put in the audit line,
which names the order number only.
This week's ideas (docs/plans/instagram-content-engine.md, part A) are behind
INSTAGRAM_CONTENT_ENGINE: /content answers them beside the board, and approve, pass and read-again
are changes, so View only is refused by the section lock. read-again spends money (engine_budget.py
says how much at most). Part B, a post's script and shot plan: approve starts writing it, every post
answer carries it as `script`, and /posts/{id}/script/{action} is every press on it. Part C, the
final pack and its Amazon links: every post answer carries it as `pack`, /posts/{id}/pack/{action}
is every press on it, and saving the Instagram link closes the steps still open but Verification.
Shoot days (docs/plans/instagram-content-planner-fixes.md, 3.4) are /shoot-days, behind
INSTAGRAM_CONTENT_ENGINE too; moving posts to a day is a change, so View only is refused.
Edit briefs (docs/plans/instagram-edit-brief.md) are behind INSTAGRAM_EDIT_BRIEF. Asking for one,
changing one and trying again spend money and are changes, so View only is refused by the section
lock; reading is open to everyone who sees the post. A clip folder is named by its place on the
post, so its link never appears in an address or an audit line.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Body, Request
from starlette.concurrency import run_in_threadpool

from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.integrations.dropbox import DropboxError
from ..seo.section_access import refusal
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import (
    best_sellers,
    brief,
    brief_data,
    collab_service,
    creator_frame,
    creator_service,
    day_plan,
    engine,
    engine_data,
    engine_ideas,
    focus,
    gift_address,
    gift_data,
    gift_links,
    gift_results,
    gift_send,
    gift_service,
    link_report,
    pack_data,
    pack_service,
    people,
    props_stock,
    sales,
    sales_service,
    script_data,
    script_service,
    service,
    shoot_days,
)
from .config import (
    calendar_on,
    content_engine_on,
    content_page_on,
    creator_work_on,
    day_plan_on,
    edit_brief_on,
    gift_amazon_on,
    gift_orders_on,
    gift_results_on,
    new_look_on,
    sales_on,
    scripts_on,
    work_page_on,
)

instagram = APIRouter(prefix="/api/instagram")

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
MISSING_TABLES = (
    "The Instagram tables are not in the database yet: run new-database-sql/instagram_calendar.sql "
    "in Supabase, then reload."
)
MISSING_GIFT_TABLE = (
    "The gift-order table is not in the database yet: run "
    "new-database-sql/instagram_gift_orders.sql (after instagram_creator_work.sql) in Supabase, "
    "then reload."
)
MISSING_GO_LIVE = (
    "The database is not ready for real gift orders yet: run "
    "new-database-sql/instagram_gift_go_live.sql (after instagram_gift_orders.sql) in Supabase, "
    "then reload."
)
MISSING_ADDRESS_TABLE = (
    "The address-link table is not in the database yet: run "
    "new-database-sql/instagram_gift_address.sql (after instagram_creator_work.sql) in Supabase, "
    "then press the button again."
)
MISSING_CREATOR_TABLES = (
    "The Instagram creator tables are not in the database yet: run "
    "new-database-sql/instagram_creator_work.sql (after instagram_calendar.sql) in Supabase, then "
    "reload."
)


def _call[T](fn: Callable[[], T]) -> T:
    """Run a service call and turn its known failures into explained HTTP errors."""
    if not calendar_on():
        raise HttpError(
            404, "The Instagram module is switched off (INSTAGRAM_CALENDAR).", "not_found"
        )
    try:
        return fn()
    except (service.InputError, people.PeopleError) as e:
        raise HttpError(400, str(e), "bad_request") from None
    except SupabaseError as e:
        message = MISSING_TABLES if e.state == "schema_missing" else e.message
        raise HttpError(_SUPABASE_STATUS.get(e.state, 502), message, e.state) from None


def _post_call(fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """As _call, for a post's answer: with its script and final pack while the content engine is
    on, with its script alone while only Gemini's scripts are."""
    if content_engine_on():
        return _call(lambda: pack_service.with_engine(fn(), _now()))
    if scripts_on():
        return _call(lambda: script_service.with_script(fn(), _now()))
    return _call(fn)


def _script_call[T](fn: Callable[[], T]) -> T:
    """As _call, for a post's script: switched off with both its switches, and missing tables name
    part B's SQL file."""
    if calendar_on() and not scripts_on():
        off = "Scripts are switched off (INSTAGRAM_GEMINI_SCRIPT, INSTAGRAM_CONTENT_ENGINE)."
        raise HttpError(404, off, "not_found")
    return _naming(script_data.SQL_FILE, fn, _call)


def _day_plan_call[T](fn: Callable[[], T]) -> T:
    """As _call, for the day plan's two reads: switched off with INSTAGRAM_DAY_PLAN."""
    if calendar_on() and not day_plan_on():
        raise HttpError(404, "The day plan is switched off (INSTAGRAM_DAY_PLAN).", "not_found")
    return _call(fn)


def _work_page_call[T](fn: Callable[[], T]) -> T:
    """As _call, for the reads that come with the Work page: switched off with it."""
    if calendar_on() and not work_page_on():
        raise HttpError(404, "The Work page is switched off (INSTAGRAM_WORK_PAGE).", "not_found")
    return _call(fn)


def _pack_call[T](fn: Callable[[], T]) -> T:
    """As _engine_call; missing tables name part C's SQL file."""
    return _naming(pack_data.SQL_FILE, fn)


def _shoot_call[T](fn: Callable[[], T]) -> T:
    """As _engine_call; missing tables name the SQL file with the filming places."""
    return _naming(focus.SQL_FILE, fn)


def _naming[T](
    sql_file: str, fn: Callable[[], T], call: Callable[[Callable[[], T]], T] | None = None
) -> T:
    """Run `fn` with `call` (_engine_call when none is given); missing tables name `sql_file`."""
    try:
        return (call or _engine_call)(fn)
    except HttpError as e:
        if e.code != "schema_missing":
            raise
        missing = f"Run {sql_file} in Supabase, then reload."
        raise HttpError(503, missing, "schema_missing") from None


def _creator_call[T](fn: Callable[[], T]) -> T:
    """As _call, for Creators and Collaborations: switched off with INSTAGRAM_CREATOR_WORK too, and
    missing tables name part 2's SQL file."""
    if calendar_on() and not creator_work_on():
        raise HttpError(
            404, "Instagram creators are switched off (INSTAGRAM_CREATOR_WORK).", "not_found"
        )
    try:
        return _call(fn)
    except HttpError as e:
        if e.code != "schema_missing":
            raise
        raise HttpError(503, MISSING_CREATOR_TABLES, "schema_missing") from None


def _engine_call[T](fn: Callable[[], T]) -> T:
    """As _call, for this week's ideas: switched off with INSTAGRAM_CONTENT_ENGINE too, and missing
    tables or columns name its SQL file."""
    if calendar_on() and not content_engine_on():
        off = "This week's ideas are switched off (INSTAGRAM_CONTENT_ENGINE)."
        raise HttpError(404, off, "not_found")
    try:
        return _call(fn)
    except HttpError as e:
        if e.code != "schema_missing":
            raise
        missing = f"Run {engine_data.SQL_FILE} in Supabase, then reload."
        raise HttpError(503, missing, "schema_missing") from None


def _focus_call[T](fn: Callable[[], T]) -> T:
    """As _call, for the month's focus: switched off with INSTAGRAM_CONTENT_ENGINE too, and a
    missing table names its SQL file."""
    if calendar_on() and not content_engine_on():
        off = "The month's focus is switched off (INSTAGRAM_CONTENT_ENGINE)."
        raise HttpError(404, off, "not_found")
    try:
        return _call(fn)
    except HttpError as e:
        if e.code != "schema_missing":
            raise
        missing = f"Run {focus.SQL_FILE} in Supabase, then reload."
        raise HttpError(503, missing, "schema_missing") from None


def _brief_call[T](fn: Callable[[], T]) -> T:
    """As _call, for edit briefs: switched off with INSTAGRAM_EDIT_BRIEF too, missing tables name
    their SQL file, and Dropbox's own words are shown."""
    if calendar_on() and not edit_brief_on():
        raise HttpError(404, "Edit briefs are switched off (INSTAGRAM_EDIT_BRIEF).", "not_found")
    try:
        return _call(fn)
    except DropboxError as e:
        raise HttpError(400 if e.kind == "path" else 502, str(e), f"dropbox_{e.kind}") from None
    except HttpError as e:
        if e.code != "schema_missing":
            raise
        missing = f"Run {brief_data.SQL_FILE} in Supabase, then reload."
        raise HttpError(503, missing, "schema_missing") from None


def _fields(body: dict[str, Any]) -> str:
    """The audit line's summary: the fields a save changed."""
    return ", ".join(sorted(k for k in body if k != "version"))[:200]


def _now() -> datetime:
    return datetime.now(UTC)


def _who(user: dict[str, Any]) -> str:
    return str(user.get("email") or user.get("name") or "team")


def _brand(idea: dict[str, Any]) -> str:
    """The audit log's brand for an idea: none for an idea meant for both brands."""
    return "" if idea["brand"] == "both" else str(idea["brand"])


def _page(value: str) -> int:
    try:
        return max(0, min(1000, int(value)))
    except TypeError, ValueError:
        return 0


# ------------------------------------------------------------------------------------------ pages
@instagram.get("/today")
def today(request: Request, brand: str = "all", person: str = "") -> dict[str, Any]:
    """Today: what is late, due today and due this week; one person's or everyone's."""
    require_perm(request, "view")
    return _call(lambda: props_stock.with_props(service.today_page(brand, person[:40], _now())))


@instagram.get("/calendar")
def calendar(request: Request, month: str, brand: str = "all") -> dict[str, Any]:
    """One month of posts with their steps."""
    require_perm(request, "view")
    return _call(lambda: service.calendar_page(brand, month[:7], _now()))


@instagram.get("/removed")
def removed(request: Request, brand: str = "all", page: str = "0") -> dict[str, Any]:
    """Calendar > Removed: the posts taken out of the calendar, to bring back."""
    require_perm(request, "view")
    return _work_page_call(lambda: service.removed_page(brand, _page(page)))


@instagram.get("/props")
def props(request: Request, day: str = "", brand: str = "all") -> dict[str, Any]:
    """What to collect for one shoot day, each product with its India stock."""
    require_perm(request, "view")
    return _work_page_call(lambda: props_stock.day_page(brand, day))


@instagram.get("/work/{kind}")
def work(request: Request, kind: str, brand: str = "all", page: str = "0") -> dict[str, Any]:
    """Scripting, Shoot & edit or Verification: the open steps of that kind."""
    require_perm(request, "view")
    return _call(lambda: service.work_page(brand, kind, _page(page), _now()))


@instagram.get("/content")
def content(request: Request, brand: str = "all") -> dict[str, Any]:
    """Content: the first page of Ideas and of each work list in one answer (one request)."""
    require_perm(request, "view")
    if not content_page_on():
        off = "The Content page is switched off (INSTAGRAM_CONTENT_PAGE)."
        raise HttpError(404, off, "not_found")
    page = engine_ideas.content_page if content_engine_on() else service.content_page
    return _call(lambda: page(brand, _now()))


@instagram.post("/content/read-again")
def read_ideas_again(request: Request) -> dict[str, Any]:
    """Read the web and write this week's ideas now, in the background."""
    user = require_perm(request, "view")
    _engine_call(lambda: engine.start(_who(user), _now()))
    audit(user, "instagram.ideas_read", "ig_research", "week")
    return {"running": True}


@instagram.post("/content/write-again")
def write_ideas_again(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Write one store's ideas again from the week's study, in the background; spends money."""
    user = require_perm(request, "view")
    brand = str(body.get("brand") or "")
    _engine_call(lambda: engine.write_again(brand, _who(user), _now()))
    audit(user, "instagram.ideas_again", "ig_research", "week", brand)
    return {"running": True}


@instagram.put("/focus")
def save_focus(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save what one store has coming in one month."""
    user = require_perm(request, "view")
    out = _focus_call(lambda: focus.save(body, _who(user), _now()))
    audit(user, "instagram.focus_save", "ig_focus", out["month"], out["brand"])
    return out


@instagram.get("/shoot-days")
def shoots_by_day(request: Request, brand: str = "all", page: str = "0") -> dict[str, Any]:
    """Shoot days: late shoots, then each day of the next four weeks with its list and posts."""
    require_perm(request, "view")
    return _shoot_call(lambda: shoot_days.page(brand, _page(page), _now()))


@instagram.get("/shoot-days/{day}/print")
def shoot_day_on_paper(request: Request, day: str, brand: str = "all") -> dict[str, Any]:
    """One day's list and all its shot plans, for the printer (read when Print is pressed)."""
    require_perm(request, "view")
    return _shoot_call(lambda: shoot_days.paper(brand, day, _now()))


@instagram.post("/shoot-days/move")
def move_shoots(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Give the ticked posts one shoot day; the answer names those that could not move."""
    user = require_perm(request, "view")
    out = _shoot_call(lambda: shoot_days.move(body, _who(user), _now()))
    summary = f"{out['moved']} moved, {len(out['not_moved'])} not"
    audit(user, "instagram.shoots_move", "ig_post", out["day"], summary=summary)
    return out


@instagram.get("/ideas")
def ideas(
    request: Request, brand: str = "all", archived: str = "", page: str = "0"
) -> dict[str, Any]:
    """The idea bank, a page at a time."""
    require_perm(request, "view")
    return _call(lambda: service.ideas_page(brand, archived == "1", _page(page), _now()))


@instagram.get("/posts/{post_id}")
def post(request: Request, post_id: str) -> dict[str, Any]:
    """One post with its words, steps, warnings and history, and its script and final pack while
    they are switched on."""
    require_perm(request, "view")
    return _call(lambda: _post_page()(post_id, _now()))


def _post_page() -> Callable[[str, datetime], dict[str, Any]]:
    """What reads a post: with its script and final pack, its script alone, or neither."""
    if content_engine_on():
        return pack_service.post_page
    return script_service.post_page if scripts_on() else service.post_page


@instagram.get("/posts/{post_id}/picture-prompts")
def picture_prompts(request: Request, post_id: str) -> dict[str, Any]:
    """A carousel's picture prompts for Higgsfield or Gemini, one a slide, read when the section is
    opened (owner, 29 Dec 2026)."""
    require_perm(request, "view")
    return _day_plan_call(lambda: day_plan.picture_prompts_page(post_id))


@instagram.get("/best-time")
def best_time(request: Request, brand: str = "", day: str = "") -> dict[str, Any]:
    """A time to post on a day, from the store's own visits by hour; asked for by a press."""
    require_perm(request, "view")
    return _day_plan_call(lambda: day_plan.best_time_page(brand, day))


@instagram.get("/posts/{post_id}/edit-brief")
def edit_brief(request: Request, post_id: str) -> dict[str, Any]:
    """A post's edit briefs: the newest finished one in full, and what is missing for a new one."""
    require_perm(request, "view")
    return _brief_call(lambda: brief.page(post_id, _now()))


@instagram.get("/posts/{post_id}/edit-brief/clips")
def edit_brief_clips(request: Request, post_id: str, folder: int = 0) -> dict[str, Any]:
    """The videos in one of the post's Dropbox folders, to tick and confirm."""
    require_perm(request, "view")
    return {"clips": _brief_call(lambda: brief.clips(post_id, folder))}


@instagram.get("/edit-briefs/{brief_id}")
def one_edit_brief(request: Request, brief_id: str) -> dict[str, Any]:
    """An earlier finished version, in full."""
    require_perm(request, "view")
    return _brief_call(lambda: brief.shown(brief_id))


@instagram.post("/posts/{post_id}/edit-brief")
def ask_edit_brief(request: Request, post_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Write edit brief: sends the confirmed clips to Google and spends money."""
    user = require_perm(request, "view")
    out = _brief_call(lambda: brief.ask(post_id, body, _who(user), _now()))
    audit(user, "instagram.edit_brief", "ig_post", post_id, summary="clips confirmed, brief asked")
    return out


@instagram.post("/edit-briefs/{brief_id}/change")
def change_edit_brief(
    request: Request, brief_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Ask for a change to a finished brief: a new version."""
    user = require_perm(request, "view")
    out = _brief_call(lambda: brief.change(brief_id, body, _who(user), _now()))
    audit(user, "instagram.edit_brief_change", "ig_edit_brief", out["id"])
    return out


@instagram.post("/edit-briefs/{brief_id}/again")
def retry_edit_brief(request: Request, brief_id: str) -> dict[str, Any]:
    """Try a failed brief again, from the clips already watched."""
    user = require_perm(request, "view")
    out = _brief_call(lambda: brief.try_again(brief_id, _now()))
    audit(user, "instagram.edit_brief_again", "ig_edit_brief", brief_id)
    return out


@instagram.get("/lists")
def lists(request: Request) -> dict[str, Any]:
    """The team's lists, lead times and days off."""
    require_perm(request, "view")
    return _call(lambda: service.lists_page(_now()))


@instagram.get("/best-sellers")
def best_seller_list(request: Request, brand: str = "", period: str = "year") -> dict[str, Any]:
    """A brand's products by units sold over a period, for a post's Products (read when opened)."""
    require_perm(request, "view")
    return _call(lambda: best_sellers.best_sellers_page(brand, period, _now()))


@instagram.get("/sales")
def sales_figures(request: Request, brand: str = "all", period: str = "30") -> dict[str, Any]:
    """Instagram > Sales: orders and net sales Instagram brought, against the period before."""
    user = require_perm(request, "view")
    out = _sales_call(lambda: sales_service.sales_page(brand, period, _now()))
    return out if sales.sees_money(user.get("access")) else sales.without_money(out)


@instagram.get("/sales/pages")
def sales_pages(request: Request, brand: str = "all", period: str = "30") -> dict[str, Any]:
    """Where they landed: the store pages Instagram visitors first opened (read when opened)."""
    user = require_perm(request, "view")
    out = _sales_call(lambda: sales_service.landing_pages(brand, period, _now()))
    return out if sales.sees_money(user.get("access")) else sales.without_money(out)


@instagram.get("/sales/links")
def sales_links(request: Request, brand: str = "all", period: str = "30") -> dict[str, Any]:
    """Sales from our own links: by post format and the top links (read when opened; new look)."""
    user = require_perm(request, "view")
    if not new_look_on():
        raise HttpError(404, "Sales from our own links come with INSTAGRAM_NEW_LOOK.", "not_found")
    out = _sales_call(lambda: sales_service.link_sales(brand, period, _now()))
    return out if sales.sees_money(user.get("access")) else sales.without_money(out)


def _sales_call[T](fn: Callable[[], T]) -> T:
    """As _call, and switched off with INSTAGRAM_SALES too."""
    if calendar_on() and not sales_on():
        raise HttpError(404, "Instagram sales are switched off (INSTAGRAM_SALES).", "not_found")
    return _call(fn)


# ------------------------------------------------------------------------------------------ saves
@instagram.post("/posts")
def create_post(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Put a post in the calendar with its six steps."""
    user = require_perm(request, "view")
    out = _post_call(lambda: service.create_post(body, _who(user), _now()))
    p = out["post"]
    audit(user, "instagram.post_create", "ig_post", p["id"], p["brand"], summary=p["title"][:120])
    return out


@instagram.patch("/posts/{post_id}")
def update_post(request: Request, post_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Change a post's fields or date, tick a warning as read, or archive it."""
    user = require_perm(request, "view")
    if scripts_on():
        _call(lambda: script_service.check_boxes_free(post_id, body, _now()))
    out = _post_call(lambda: service.update_post(post_id, body, _who(user), _now()))
    p = out["post"]
    fields = ", ".join(sorted(k for k in body if k != "version"))[:200]
    audit(user, "instagram.post_change", "ig_post", p["id"], p["brand"], summary=fields)
    return out


@instagram.patch("/posts/{post_id}/steps/{step}")
def save_step(
    request: Request, post_id: str, step: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Mark a step Done, Skipped or To do, give it an owner or a date."""
    user = require_perm(request, "view")
    out = _post_call(lambda: service.save_step(post_id, step, body, _who(user), _now()))
    p = out["post"]
    audit(user, "instagram.step_change", "ig_post", p["id"], p["brand"], summary=step)
    return out


@instagram.post("/posts/{post_id}/send-back")
def send_back(request: Request, post_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Verification sends the post back to Script or Editing with a note."""
    user = require_perm(request, "view")
    out = _post_call(lambda: service.send_back(post_id, body, _who(user), _now()))
    p = out["post"]
    audit(
        user,
        "instagram.send_back",
        "ig_post",
        p["id"],
        p["brand"],
        summary=str(body.get("to"))[:20],
    )
    return out


@instagram.post("/ideas")
def create_idea(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Add an idea to the bank."""
    user = require_perm(request, "view")
    out = _call(lambda: service.create_idea(body, _who(user), _now()))
    i = out["idea"]
    audit(user, "instagram.idea_create", "ig_idea", i["id"], _brand(i), summary=i["title"][:120])
    return out


@instagram.patch("/ideas/{idea_id}")
def update_idea(request: Request, idea_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Change an idea, or archive / bring it back."""
    user = require_perm(request, "view")
    change = engine_ideas.change_idea if content_engine_on() else service.update_idea
    out = _call(lambda: change(idea_id, body, _who(user), _now()))
    i = out["idea"]
    fields = ", ".join(sorted(k for k in body if k != "version"))[:200]
    audit(user, "instagram.idea_change", "ig_idea", i["id"], _brand(i), summary=fields)
    return out


@instagram.post("/ideas/{idea_id}/approve")
def approve_idea(request: Request, idea_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Approve one of this week's ideas: it becomes a post in the calendar."""
    user = require_perm(request, "view")
    out = _engine_call(lambda: engine_ideas.approve_and_write(idea_id, body, _who(user), _now()))
    summary = f"{out['title'][:100]}: {out['publish_day']}"
    audit(user, "instagram.idea_approve", "ig_idea", idea_id, out["brand"], summary=summary)
    return out


@instagram.post("/posts/{post_id}/script/{action}")
def change_script(
    request: Request, post_id: str, action: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """A press on a post's script and shot plan (script_service.ACTIONS); write spends money."""
    user = require_perm(request, "view")
    out = _script_call(lambda: script_service.act(post_id, action, body, _who(user), _now()))
    out = pack_service.with_pack(out, _now())
    p = out["post"]
    audit(user, "instagram.script_change", "ig_post", p["id"], p["brand"], summary=action)
    return out


@instagram.post("/posts/{post_id}/pack/{action}")
def change_pack(
    request: Request, post_id: str, action: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """A press on a post's final pack and links (pack_service.ACTIONS); write spends money, and so
    may final-cut."""
    user = require_perm(request, "view")
    out = _pack_call(lambda: pack_service.act(post_id, action, body, _who(user), _now()))
    p = out["post"]
    audit(user, "instagram.pack_change", "ig_post", p["id"], p["brand"], summary=action)
    return out


@instagram.post("/ideas/{idea_id}/pass")
def pass_idea(request: Request, idea_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Pass on one of this week's ideas, with an optional reason."""
    user = require_perm(request, "view")
    out = _engine_call(lambda: engine_ideas.pass_on(idea_id, body, _who(user)))
    audit(user, "instagram.idea_pass", "ig_idea", out["id"], out["brand"])
    return out


@instagram.post("/calendar/fill")
def fill_month(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Count, or with write true add, a month's posts from the brand's weekly series."""
    user = require_perm(request, "view")
    out = _call(lambda: service.fill_month(body, _who(user), _now()))
    if out["written"]:
        summary = f"{out['month']}: {out['added']} posts from the weekly series"
        audit(user, "instagram.month_fill", "ig_post", out["month"], out["brand"], summary=summary)
    return out


@instagram.put("/lists")
def save_lists(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save the team's purposes, pillars, formats, lead times, days off, weekly series or who
    usually does each step."""
    user = require_perm(request, "view")
    out = _call(lambda: service.save_lists(body, _who(user), _now()))
    audit(
        user, "instagram.lists_save", "ig_list", "lists", "", summary=", ".join(sorted(body))[:200]
    )
    return out


@instagram.post("/lists/open-steps")
def give_open_steps(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Count, or with write true give, a brand's open steps without a person to its usual people."""
    user = require_perm(request, "view")
    out = _call(lambda: people.give_open_steps(body, _who(user)))
    if out["written"]:
        summary = f"{out['steps']} open steps of {out['posts']} posts given to the usual people"
        audit(user, "instagram.open_steps", "ig_post", "", out["brand"], summary=summary)
    return out


# -------------------------------------------------------------- part 2: creators and collaborations
CW = "/creator-work"


@instagram.get(f"{CW}/creators")
def creators(
    request: Request,
    brand: str = "all",
    q: str = "",
    decision: str = "",
    archived: str = "",
    page: str = "0",
) -> dict[str, Any]:
    """The creator list, 50 a page, searched by handle and filtered by decision."""
    require_perm(request, "view")
    return _creator_call(
        lambda: creator_service.creators_page(
            brand, q[:40], decision[:20], archived == "1", _page(page), _now()
        )
    )


@instagram.get(f"{CW}/creators/{{creator_id}}")
def creator(request: Request, creator_id: str) -> dict[str, Any]:
    """One creator with their gift rounds and history."""
    user = require_perm(request, "view")
    return _gift_money(
        user, _creator_call(lambda: creator_service.creator_page(creator_id, _now()))
    )


@instagram.post(f"{CW}/creators")
def create_creator(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Add a creator to the research list."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: creator_service.create_creator(body, _who(user), _now()))
    cid = out["creator"]["id"]
    audit(user, "instagram.creator_create", "ig_creator", cid, "", summary=_fields(body))
    return out


@instagram.patch(f"{CW}/creators/{{creator_id}}")
def update_creator(
    request: Request, creator_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Change a creator, or mark them Do not work with."""
    user = require_perm(request, "view")
    out = _creator_call(
        lambda: creator_service.update_creator(creator_id, body, _who(user), _now())
    )
    cid = out["creator"]["id"]
    audit(user, "instagram.creator_change", "ig_creator", cid, "", summary=_fields(body))
    return out


@instagram.post(f"{CW}/creators/{{creator_id}}/forget")
def forget_creator(
    request: Request, creator_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Forget a creator for good (Full access; confirmed by typing the handle)."""
    user = require_perm(request, "view")
    out = _creator_call(
        lambda: creator_service.forget_creator(creator_id, body, _who(user), _now())
    )
    audit(user, "instagram.creator_forget", "ig_creator", out["forgotten"], "", summary="forgotten")
    return out


@instagram.get(f"{CW}/collabs")
def collabs(
    request: Request,
    brand: str = "all",
    group: str = "",
    period: str = "90",
    page: str = "0",
) -> dict[str, Any]:
    """The period's results and a page of gift rounds in one stage group."""
    user = require_perm(request, "view")
    out = _creator_call(
        lambda: collab_service.collabs_page(brand, group[:20], _page(period), _page(page), _now())
    )
    return _gift_money(user, out)


@instagram.get(f"{CW}/collabs/weeks")
def outreach_weeks(request: Request, brand: str = "all") -> dict[str, Any]:
    """Weekly outreach: the last eight weeks per brand, read when the card is opened. Declared
    before the one-round address, which would otherwise take "weeks" for a round id."""
    require_perm(request, "view")
    return _creator_call(lambda: collab_service.outreach_weeks_page(brand, _now()))


@instagram.get(f"{CW}/collabs/{{collab_id}}")
def collab(request: Request, collab_id: str) -> dict[str, Any]:
    """One gift round with its stages, what is due, its code's results and history."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: collab_service.collab_page(collab_id, _now()))
    return _gift_money(user, out)


@instagram.post(f"{CW}/collabs")
def create_collab(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Start a gift round with a creator for one brand."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: collab_service.create_collab(body, _who(user), _now()))
    c = out["collab"]
    audit(user, "instagram.collab_create", "ig_collab", c["id"], c["brand"], summary="created")
    return out


@instagram.patch(f"{CW}/collabs/{{collab_id}}")
def update_collab(request: Request, collab_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Date or skip stages, or change a gift round's fields."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: collab_service.update_collab(collab_id, body, _who(user), _now()))
    c = out["collab"]
    audit(user, "instagram.collab_change", "ig_collab", c["id"], c["brand"], summary=_fields(body))
    return out


@instagram.post(f"{CW}/collabs/{{collab_id}}/reshare")
def plan_reshare(request: Request, collab_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Plan a reshare of the creator's post in the calendar."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: collab_service.plan_reshare(collab_id, body, _who(user), _now()))
    c = out["collab"]
    audit(user, "instagram.collab_reshare", "ig_collab", c["id"], c["brand"], summary="reshare")
    return out


@instagram.get(f"{CW}/lists")
def creator_lists(request: Request) -> dict[str, Any]:
    """The creator lists, weights, cut-offs, timings and templates, with the templates' warnings."""
    require_perm(request, "view")
    return _creator_call(lambda: creator_frame.lists_page(_now()))


@instagram.put(f"{CW}/lists")
def save_creator_lists(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save the creator lists, weights, cut-offs, timings or templates."""
    user = require_perm(request, "view")
    out = _creator_call(lambda: creator_frame.save_lists(body, _who(user), _now()))
    audit(
        user, "instagram.creator_lists_save", "ig_list", "creator_lists", "", summary=_fields(body)
    )
    return out


# ------------------------------------------------------------------------------------ gift orders
GIFTS = "/gift-orders"


def _gift_call[T](fn: Callable[[], T]) -> T:
    """As _creator_call, for Gift orders: switched off with INSTAGRAM_GIFT_ORDERS too, and a missing
    table names its SQL file."""
    if creator_work_on() and not gift_orders_on():
        raise HttpError(
            404, "Instagram gift orders are switched off (INSTAGRAM_GIFT_ORDERS).", "not_found"
        )
    try:
        return _creator_call(lambda: _with_gift_columns(fn))
    except HttpError as e:
        if e.code != "schema_missing" or e.message == MISSING_GO_LIVE:
            raise
        missing = MISSING_GO_LIVE if gift_amazon_on() else MISSING_GIFT_TABLE
        raise HttpError(503, missing, "schema_missing") from None


def _with_gift_columns[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except SupabaseError as e:
        if e.code != gift_data.UNDEFINED_COLUMN:
            raise
        raise HttpError(503, MISSING_GO_LIVE, "schema_missing") from None


def _gift_money(user: dict[str, Any], out: dict[str, Any]) -> dict[str, Any]:
    return out if sales.sees_money(user.get("access")) else sales.without_money(out)


@instagram.get(GIFTS)
def gift_orders(
    request: Request, brand: str = "all", page: str = "0", days: str = "90"
) -> dict[str, Any]:
    """A page of gift orders, newest first, with the period's totals."""
    user = require_perm(request, "view")
    period = _whole_days(days)
    out = _gift_call(lambda: gift_results.orders_page(brand, period, _page(page), _now()))
    return _gift_money(user, out)


def _whole_days(days: str) -> int:
    return int(days) if days.isascii() and days.isdigit() and len(days) < 5 else 0


def _results_call[T](fn: Callable[[], T]) -> T:
    """As _gift_call, for gift results: switched off with INSTAGRAM_GIFT_RESULTS too, and missing
    tables name their SQL file."""
    if gift_orders_on() and not gift_results_on():
        off = "Gift results are switched off (INSTAGRAM_GIFT_RESULTS)."
        raise HttpError(404, off, "not_found")
    return _gift_call(lambda: _with_results_tables(fn))


def _with_results_tables[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except SupabaseError as e:
        if not gift_data.not_set_up(e):
            raise
        raise HttpError(503, gift_links.MISSING_SQL, "results_tables_missing") from None


@instagram.get(f"{GIFTS}/results")
def gift_results_by_creator(
    request: Request, brand: str = "all", days: str = "90"
) -> dict[str, Any]:
    """What the gifts sent in the period brought in against their worth, by creator."""
    user = require_perm(request, "view")
    period = _whole_days(days)
    return _gift_money(user, _results_call(lambda: gift_results.results(brand, period, _now())))


@instagram.get(f"{GIFTS}/reports")
def gift_reports(request: Request, brand: str = "all", page: str = "0") -> dict[str, Any]:
    """The saved Amazon Attribution reports and the names in them without a gift."""
    user = require_perm(request, "view")
    return _gift_money(user, _results_call(lambda: gift_links.reports_page(brand, _page(page))))


@instagram.post(f"{GIFTS}/reports")
async def upload_gift_report(
    request: Request, brand: str = "", first: str = "", last: str = ""
) -> dict[str, Any]:
    """Save Amazon's Attribution report (the file is the body) for the days first to last."""
    user = require_perm(request, "view")
    content = await _file_of(request)
    out = await run_in_threadpool(
        lambda: _results_call(
            lambda: gift_links.upload_report(brand, (first, last), content, _who(user), _now())
        )
    )
    return _audit_report(user, "gift_report_upload", out)


async def _file_of(request: Request) -> bytes:
    """The uploaded file, read only up to its limit, whatever length the browser announced."""
    content = bytearray()
    async for part in request.stream():
        content += part
        if len(content) > link_report.MAX_BYTES:
            raise HttpError(413, "The file is larger than 5 MB. Choose a shorter period in Amazon.")
    return bytes(content)


@instagram.post(f"{GIFTS}/reports/remove")
def remove_gift_report(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Remove one saved report."""
    user = require_perm(request, "view")
    brand, days = str(body.get("brand") or ""), (str(body.get("first")), str(body.get("last")))
    out = _results_call(lambda: gift_links.remove_report(brand, days, _now()))
    return _audit_report(user, "gift_report_remove", out)


def _audit_report(user: dict[str, Any], what: str, out: dict[str, Any]) -> dict[str, Any]:
    days = f"{out['first_day']} to {out['last_day']}"
    audit(user, f"instagram.{what}", "ig_gift_link_sales", days, out["brand"], summary=days)
    return out


@instagram.post(f"{GIFTS}/reports/name")
def link_gift_report_name(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Link a name of the reports to a gift, or to none again."""
    user = require_perm(request, "view")
    out = _results_call(lambda: gift_links.link_name(body))
    number = out["gift"] or "no gift"
    audit(user, "instagram.gift_report_name", "ig_gift_link_sales", number, out["brand"])
    return out


@instagram.post(f"{GIFTS}/margins")
def save_gift_margins(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save what is left of each $100 sold, per brand."""
    user = require_perm(request, "view")
    out = _results_call(lambda: gift_links.save_margins(body, _who(user)))
    audit(user, "instagram.gift_margins", "ig_setting", gift_links.MARGINS, "all")
    return out


@instagram.post(f"{GIFTS}/typed-cost")
def answer_typed_gift_cost(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Whether a round's typed gift cost is the same gift as its real order."""
    user = require_perm(request, "view")
    collab_id = str(body.get("collab_id") or "")
    out = _results_call(lambda: gift_links.answer_typed_cost(collab_id, body, _who(user)))
    audit(user, "instagram.gift_typed_cost", "ig_collab", out["collab_id"], out["brand"])
    return out


@instagram.post(f"{GIFTS}/{{order_id}}/link")
def save_gift_link(request: Request, order_id: str, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Save a gift's Amazon Attribution link; an empty one takes it away."""
    user = require_perm(request, "view")
    out = _results_call(lambda: gift_links.save_link(order_id, body, _who(user)))
    ref = out["order_ref"]
    audit(user, "instagram.gift_link", "ig_gift_order", order_id, out["brand"], summary=ref)
    return out


@instagram.get(f"{GIFTS}/rounds")
def gift_rounds(request: Request, q: str = "", brand: str = "all") -> dict[str, Any]:
    """Open gift rounds whose creator's handle contains what was typed."""
    require_perm(request, "view")
    return _gift_call(lambda: gift_service.rounds_for_gift(brand, q[:40]))


@instagram.get(f"{GIFTS}/choices")
def gift_choices(request: Request, round: str = "") -> dict[str, Any]:
    """The chosen round and each size of its prints with Amazon's stock; for a person who may send,
    also the address the creator sent."""
    user = require_perm(request, "view")
    out = _gift_call(lambda: gift_links.with_typed_cost(gift_service.gift_choices(round)))
    if refusal(user.get("access"), "POST", f"/api/instagram{GIFTS}") is None:
        out["address_link"] = gift_address.received_for(out["round"]["id"], _now())
    return _gift_money(user, out)


@instagram.post(f"{GIFTS}/address-link")
def make_address_link(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Make a creator's private address link for a round, replacing an earlier one."""
    user = require_perm(request, "view")
    out = _gift_call(
        lambda: _with_address_table(lambda: gift_address.make_link(body, _who(user), _now()))
    )
    collab_id = str(body.get("collab_id"))
    audit(user, "instagram.gift_address_link", "ig_collab", collab_id, "", summary=out["round"])
    return out


def _with_address_table[T](fn: Callable[[], T]) -> T:
    try:
        return fn()
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        raise HttpError(503, MISSING_ADDRESS_TABLE, "address_table_missing") from None


def _ask_amazon_call[T](fn: Callable[[], T]) -> T:
    """As _gift_call, for what asks Amazon: switched off with INSTAGRAM_GIFT_AMAZON too."""
    if gift_orders_on() and not gift_amazon_on():
        off = "Asking Amazon about gifts is switched off (INSTAGRAM_GIFT_AMAZON)."
        raise HttpError(404, off, "not_found")
    return _gift_call(fn)


@instagram.get(f"{GIFTS}/stock")
def gift_stock(request: Request, round: str = "") -> dict[str, Any]:
    """Amazon's stock now for the sizes of the chosen round's prints."""
    require_perm(request, "view")
    return _ask_amazon_call(lambda: gift_send.stock_for_round(round))


@instagram.post(f"{GIFTS}/speeds")
def gift_speeds(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Amazon's fee and arrival dates per speed. Places nothing and stores nothing."""
    require_perm(request, "view")
    return _ask_amazon_call(lambda: gift_send.speeds_for_gift(body))


def _audit_gift(user: dict[str, Any], what: str, out: dict[str, Any]) -> dict[str, Any]:
    """One audit line: the order's number and state, never the address, the note or money."""
    o = out["order"]
    summary = f"{o['order_ref']}: {o['state']}"
    audit(user, f"instagram.{what}", "ig_gift_order", o["id"], o["brand"], summary=summary)
    return out


@instagram.post(f"{GIFTS}/send")
def send_gift(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Send a REAL gift: Amazon packs, ships and charges for it."""
    user = require_perm(request, "view")
    out = _ask_amazon_call(lambda: gift_send.send_gift(body, _who(user), _now()))
    return _audit_gift(user, "gift_order_send", out)


@instagram.post(f"{GIFTS}/{{order_id}}/send-again")
def send_gift_again(
    request: Request, order_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Send the identical order again after Amazon left it unclear."""
    user = require_perm(request, "view")
    out = _ask_amazon_call(lambda: gift_send.send_again(order_id, body, _who(user), _now()))
    return _audit_gift(user, "gift_order_send", out)


@instagram.post(GIFTS)
def create_gift_order(request: Request, body: dict[str, Any] = _BODY) -> dict[str, Any]:
    """Make a test gift order. The address and note are checked, then dropped."""
    user = require_perm(request, "view")
    out = _gift_call(lambda: gift_service.create_gift_order(body, _who(user), _now()))
    o = out["order"]
    audit(
        user,
        "instagram.gift_order_test",
        "ig_gift_order",
        o["id"],
        o["brand"],
        summary=o["order_ref"],
    )
    return out


@instagram.post(f"{GIFTS}/{{order_id}}/cancel")
def cancel_gift_order(
    request: Request, order_id: str, body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Cancel a gift order: a real one at Amazon, while Amazon still allows it."""
    user = require_perm(request, "view")
    out = _gift_call(lambda: gift_send.cancel(order_id, body, _who(user), _now()))
    o = out["order"]
    audit(
        user,
        "instagram.gift_order_cancel",
        "ig_gift_order",
        o["id"],
        o["brand"],
        summary=o["order_ref"],
    )
    return out

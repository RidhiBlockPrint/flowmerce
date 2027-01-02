"""Reads and writes of the Instagram tables (new-database-sql/instagram_calendar.sql): ig_post,
ig_post_step, ig_idea, ig_list_item, ig_setting and ig_history, plus the Team list from Settings →
Team through the sign-in table's own helper (seo/accounts_store.py).

Safe to repeat and safe with two people at once (owner rule, 7 Dec 2026):
  * a new post or idea carries an id the page made, so the same click saved twice makes one row;
  * every change to a post, an idea or the team's lists first claims its version in one database
    step (`claim_post`, `claim_idea`, `claim_lists`): the version must still be the one the person
    read, otherwise nothing is written and they are told who changed it first;
  * the writes that follow a claim (a post's steps, the list rows) are separate calls. If one of
    them fails, the claim has already raised the version: the person is told what was saved and
    what to do (service._then_write), and saving again repeats the write safely.
Only the new database has these tables; elsewhere every function raises SupabaseError
'schema_missing'. Nothing is kept between requests except the two store rows.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any

from ..shipping.supabase import Page, SupabaseClient, SupabaseError
from .config import BRAND_STORE, NEW_DB_SCHEMA, instagram_client, scripts_on

log = logging.getLogger(__name__)

POST, STEP, IDEA, LIST, SETTING, HISTORY = (
    "ig_post",
    "ig_post_step",
    "ig_idea",
    "ig_list_item",
    "ig_setting",
    "ig_history",
)
STEP_COLUMNS = "step,owner_id,due_on,due_by_hand,state,done_on"
POST_COLUMNS = (
    "id,store_id,idea_id,title,format,purpose,pillar,publish_at,publish_day,hook,script,shot_list,"
    "voiceover,on_screen_text,caption,cta,hashtags,audio,alt_text,notes,products,assets,ai_media,"
    "ai_label_on,read_warnings,instagram_url,posted_at,archived,version,updated_by,updated_at,"
    "props,pinned_comment,story_frames,edit_prompts"
)
# Where the post is filmed: a column of instagram_month_plan.sql, read only while the engine is on.
PLACE_COLUMN = "place"
POST_BRIEF = (
    "id,store_id,title,format,purpose,pillar,publish_at,publish_day,ai_media,archived,version"
)
# What the brand-rule warnings read (checks.py), for the lists that show a post's warnings.
CHECKED_COLUMNS = (
    "hook,script,voiceover,on_screen_text,caption,hashtags,ai_label_on,products,read_warnings,"
    "pinned_comment,story_frames"
)
IDEA_COLUMNS = (
    "id,store_id,title,description,format,pillar,purpose,hooks,products,shoot_needs,season,source,"
    "archived,version,created_by,updated_by,updated_at"
)
# Only what says who has a day (days_held, post_of_idea).
HELD_COLUMNS = "id,store_id,idea_id,title,format,publish_day,version,archived"
# A removed post as Calendar > Removed lists it: enough to know it and to bring it back.
REMOVED_COLUMNS = "id,store_id,title,format,publish_day,version,updated_by,updated_at"
PROP_STOCK = "ig_prop_stock"  # a read-only view (new-database-sql/instagram_prop_stock.sql)
IDS_A_READ = HANDLES_A_READ = 80  # so the address of one read stays short
MAX_ROWS = 500
# Every step of a step's post, read beside it only for the step dots of the new look
# (docs/plans/instagram-look.md, 2.2): the due day says whether the post's current step is late.
POST_STEP_DOTS = f"steps:{STEP}(step,state,due_on)"
# What Shoot days (shoot_days.py) reads of a step's post on top: the rest of the words its shot plan
# fills, and the plan itself as `written`.
POST_SHOT_PLAN = (
    f"{PLACE_COLUMN},shot_list,props,{POST_STEP_DOTS},"
    "written:ig_script(state,kind,plan,filled,good_at,started_at)"
)

_stores: dict[str, dict[str, Any]] = {}


def _client(c: SupabaseClient | None = None) -> SupabaseClient:
    client = c or instagram_client()
    if getattr(getattr(client, "cfg", None), "schema", None) != NEW_DB_SCHEMA:
        raise SupabaseError(
            "schema_missing",
            "The Instagram tables are kept only in the new database (schema flowmerce).",
        )
    return client


def now_iso() -> str:
    """The current moment, UTC, as stored in `updated_at` columns."""
    return datetime.now(UTC).isoformat()


# ------------------------------------------------------------------------------------------ stores
def store(brand: str, c: SupabaseClient | None = None) -> dict[str, Any]:
    """The brand's flowmerce.store row (id, workspace_id, code, timezone, currency), kept for the
    process's life (a store's id, time zone and currency do not change)."""
    code = BRAND_STORE[brand]
    hit = _stores.get(code)
    if hit is not None:
        return hit
    rows = (
        _client(c)
        .select(
            "store",
            [("select", "id,workspace_id,code,timezone,currency"), ("code", f"eq.{code}")],
            limit=1,
        )
        .rows
    )
    if not rows:
        raise SupabaseError("not_found", f"Store {code} is not set up in the new database.")
    _stores[code] = rows[0]
    return rows[0]


def forget_stores() -> None:
    """Forget the kept store rows (tests)."""
    _stores.clear()


# ------------------------------------------------------------------------------------------ posts
def posts_between(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The posts (archived ones too) whose post date is from `first` to `last`, with their steps."""
    return (
        _client(c)
        .select(
            POST,
            [
                ("select", f"{POST_BRIEF},steps:{STEP}({STEP_COLUMNS})"),
                ("store_id", f"in.({','.join(store_ids)})"),
                ("publish_day", f"gte.{first.isoformat()}"),
                ("publish_day", f"lte.{last.isoformat()}"),
                ("order", "publish_at.asc"),
            ],
            limit=MAX_ROWS,
        )
        .rows
    )


def post(post_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One post with all its fields and steps, read fresh."""
    params = [("select", f"{post_columns()},steps:{STEP}({STEP_COLUMNS})"), ("id", f"eq.{post_id}")]
    rows = _client(c).select(POST, params, limit=1).rows
    return rows[0] if rows else None


def removed_posts(
    store_ids: list[str], *, offset: int, limit: int, c: SupabaseClient | None = None
) -> Page:
    """A page of archived posts, the last one removed first. The page's total counts them all."""
    params = [
        ("select", REMOVED_COLUMNS),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("archived", "eq.true"),
        ("order", "updated_at.desc"),
    ]
    return _client(c).select(POST, params, count=True, offset=offset, limit=limit)


def posts_to_film(
    ids: list[str], extra: str, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """These posts as Shoot days reads them, `extra` naming what is read on top (POST_SHOT_PLAN)."""
    columns = ("select", f"{POST_BRIEF},{CHECKED_COLUMNS},{extra}")
    out: list[dict[str, Any]] = []
    for at in range(0, len(ids), IDS_A_READ):
        some = ("id", f"in.({','.join(ids[at : at + IDS_A_READ])})")
        out += _client(c).select(POST, [columns, some], limit=MAX_ROWS).rows
    return out


def prop_stock(
    store_ids: list[str], handles: list[str], c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The India stock of these products ({store_id, handle, sizes, sizes_found,
    units_for_sale, as_of}); a product that has left the shop has no row."""
    out: list[dict[str, Any]] = []
    for at in range(0, len(handles), HANDLES_A_READ):
        some = ",".join(_quoted(h) for h in handles[at : at + HANDLES_A_READ])
        params = [
            ("select", "store_id,handle,sizes,sizes_found,units_for_sale,as_of"),
            ("store_id", f"in.({','.join(store_ids)})"),
            ("handle", f"in.({some})"),
        ]
        out += _client(c).select(PROP_STOCK, params, limit=MAX_ROWS).rows
    return out


def _quoted(value: str) -> str:
    """A stored text inside an in.() filter, so a comma or bracket in it cannot change the read."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def post_columns() -> str:
    """The columns of a whole post; its filming place only while scripts are written."""
    return f"{POST_COLUMNS},{PLACE_COLUMN}" if scripts_on() else POST_COLUMNS


def days_held(
    store_ids: list[str], first: date, last: date, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """The posts not archived from `first` to `last`, only as far as it matters who has which day:
    for the content engine, which looks four months ahead (week_plan.py)."""
    params = [
        ("select", HELD_COLUMNS),
        ("store_id", f"in.({','.join(store_ids)})"),
        ("archived", "eq.false"),
        ("publish_day", f"gte.{first.isoformat()}"),
        ("publish_day", f"lte.{last.isoformat()}"),
        ("order", "publish_day.asc"),
    ]
    return _client(c).select(POST, params, limit=MAX_ROWS).rows


def post_of_idea(idea_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """The post an idea became, as days_held answers it; None when there is none yet."""
    params = [("select", HELD_COLUMNS), ("idea_id", f"eq.{idea_id}"), ("archived", "eq.false")]
    return next(iter(_client(c).select(POST, params, limit=1).rows), None)


def posts_made_by(by: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The posts one maker put in the calendar (the content-calendar import), with the boxes the
    Notes move fills (owner, 18 Dec 2026; docs/plans/instagram-calendar-sheet-gaps.md)."""
    columns = "id,store_id,title,format,notes,props,pinned_comment,story_frames,version,created_by"
    return (
        _client(c)
        .select(POST, [("select", columns), ("created_by", f"eq.{by}")], limit=MAX_ROWS)
        .rows
    )


def post_ids(ids: list[str], c: SupabaseClient | None = None) -> set[str]:
    """Which of these post ids are stored (archived posts too)."""
    if not ids:
        return set()
    rows = (
        _client(c)
        .select(POST, [("select", "id"), ("id", f"in.({','.join(ids)})")], limit=len(ids))
        .rows
    )
    return {str(r["id"]) for r in rows}


def open_steps(
    store_ids: list[str],
    until: date,
    steps: tuple[str, ...] | None = None,
    *,
    since: date | None = None,
    owner: str | None = None,
    offset: int = 0,
    limit: int = MAX_ROWS,
    post_extra: str = "",
    c: SupabaseClient | None = None,
) -> Page:
    """Open (To do) steps due from `since` (any date when None) up to `until`, soonest first; only
    the given `steps`, only `owner`'s, when named. `post_extra` names more of the post to read
    (POST_STEP_DOTS). The page's total counts every match."""
    filters = [("due_on", f"lte.{until.isoformat()}")]
    if since is not None:
        filters.append(("due_on", f"gte.{since.isoformat()}"))
    found = [*filters, *_named(steps), *_owner(owner)]
    return _open_steps(store_ids, found, "due_on.asc", (offset, limit), post_extra, c)


def late_steps(
    store_ids: list[str],
    today: date,
    steps: tuple[str, ...] | None = None,
    *,
    owner: str | None = None,
    limit: int = MAX_ROWS,
    post_extra: str = "",
    c: SupabaseClient | None = None,
) -> Page:
    """Open steps due before `today` (only the given `steps`, when named), most recent first, so on
    a long list the oldest fall off, never yesterday's. The page's total counts every late step."""
    filters = [("due_on", f"lt.{today.isoformat()}"), *_named(steps), *_owner(owner)]
    return _open_steps(store_ids, filters, "due_on.desc", (0, limit), post_extra, c)


def steps_without_person(store_id: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """Every open step of the store's posts not archived that has nobody: {post_id, step}, read to
    the last page (people.py gives them to the usual people)."""
    params = [
        ("select", f"post_id,step,post:{POST}!inner(id)"),
        ("state", "eq.todo"),
        ("owner_id", "is.null"),
        ("post.store_id", f"eq.{store_id}"),
        ("post.archived", "eq.false"),
        ("order", "post_id.asc,step.asc"),
    ]
    cl = _client(c)
    out: list[dict[str, Any]] = []
    while True:
        rows = cl.select(STEP, params, offset=len(out), limit=MAX_ROWS).rows
        out += [{"post_id": r["post_id"], "step": r["step"]} for r in rows]
        if len(rows) < MAX_ROWS:
            return out


def give_steps(
    post_ids: list[str], steps: list[str], owner: str, by: str, c: SupabaseClient | None = None
) -> list[dict[str, Any]]:
    """Give these steps of these posts to `owner`, in one step and only where a step is still To do
    and still has nobody; the steps that were given."""
    still_free = [
        ("post_id", f"in.({','.join(post_ids)})"),
        ("step", f"in.({','.join(steps)})"),
        ("state", "eq.todo"),
        ("owner_id", "is.null"),
    ]
    values = {"owner_id": owner, "updated_by": by, "updated_at": now_iso()}
    return _client(c).update_returning(STEP, still_free, values)


def _open_steps(
    store_ids: list[str],
    filters: list[tuple[str, str]],
    order: str,
    window: tuple[int, int],
    post_extra: str,
    c: SupabaseClient | None,
) -> Page:
    """Open steps of posts not archived, each with its post and the words its warnings read;
    `window` is (offset, limit)."""
    post = ",".join(part for part in (POST_BRIEF, CHECKED_COLUMNS, post_extra) if part)
    params = [
        ("select", f"post_id,{STEP_COLUMNS},post:{POST}!inner({post})"),
        ("state", "eq.todo"),
        ("post.store_id", f"in.({','.join(store_ids)})"),
        ("post.archived", "eq.false"),
        *filters,
        ("order", order),
    ]
    offset, limit = window
    return _client(c).select(STEP, params, count=True, offset=offset, limit=limit)


def _named(steps: tuple[str, ...] | None) -> list[tuple[str, str]]:
    return [("step", f"in.({','.join(steps)})")] if steps else []


def _owner(owner: str | None) -> list[tuple[str, str]]:
    return [("owner_id", f"eq.{owner}")] if owner else []


def insert_post(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a new post. Its id comes from the page, so a second identical save is refused by the
    database as a duplicate ('conflict'); the service then finishes the stored post's steps."""
    _client(c).insert(POST, row)


def add_missing_steps(steps: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Add the post's steps that are not stored yet; a stored step is left as it is, so a click
    saved twice never undoes work marked in between."""
    if not steps:
        return
    cl = _client(c)
    stored = cl.select(
        STEP, [("select", "step"), ("post_id", f"eq.{steps[0]['post_id']}")], limit=10
    ).rows
    have = {r["step"] for r in stored}
    cl.upsert(STEP, [s for s in steps if s["step"] not in have], "post_id,step")


def claim_post(
    post_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Change the post only while its version is still `version` (and raise it by one), in one step.
    None when someone else changed it first."""
    rows = _client(c).update_returning(
        POST,
        [("id", f"eq.{post_id}"), ("version", f"eq.{version}")],
        {**values, "version": version + 1},
    )
    return rows[0] if rows else None


def save_steps(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Store the given step rows (each names its post and step)."""
    _client(c).upsert(STEP, rows, "post_id,step")


# ------------------------------------------------------------------------------------------ ideas
def ideas(
    workspace_id: str,
    store_id: str | None,
    *,
    archived: bool,
    offset: int,
    limit: int,
    also: Sequence[tuple[str, str]] = (),
    c: SupabaseClient | None = None,
) -> Page:
    """A page of ideas, newest change first: the brand's own and those for both brands (all of them
    when `store_id` is None). `also` narrows it further (engine_data.BANK_ONLY)."""
    params = [
        ("select", IDEA_COLUMNS),
        ("workspace_id", f"eq.{workspace_id}"),
        ("archived", f"eq.{str(archived).lower()}"),
        *also,
        ("order", "updated_at.desc"),
    ]
    if store_id:
        params.append(("or", f"(store_id.is.null,store_id.eq.{store_id})"))
    return _client(c).select(IDEA, params, count=True, offset=offset, limit=limit)


def idea(idea_id: str, c: SupabaseClient | None = None) -> dict[str, Any] | None:
    """One idea, read fresh."""
    rows = (
        _client(c).select(IDEA, [("select", IDEA_COLUMNS), ("id", f"eq.{idea_id}")], limit=1).rows
    )
    return rows[0] if rows else None


def insert_idea(row: dict[str, Any], c: SupabaseClient | None = None) -> None:
    """Add a new idea (its id comes from the page)."""
    _client(c).insert(IDEA, row)


def claim_idea(
    idea_id: str, version: int, values: dict[str, Any], c: SupabaseClient | None = None
) -> dict[str, Any] | None:
    """Change the idea only while its version is still `version`; None when someone was first."""
    rows = _client(c).update_returning(
        IDEA,
        [("id", f"eq.{idea_id}"), ("version", f"eq.{version}")],
        {**values, "version": version + 1},
    )
    return rows[0] if rows else None


# ------------------------------------------------------------------------------------------ lists
def list_items(workspace_id: str, c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The team's own list rows (archived too). Empty, and logged, while the table is missing."""
    return _quietly(
        "lists",
        lambda: (
            _client(c)
            .select(
                LIST,
                [
                    ("select", "kind,key,label,colour,sort,archived"),
                    ("workspace_id", f"eq.{workspace_id}"),
                    ("order", "sort.asc"),
                ],
            )
            .rows
        ),
    )


def save_list_items(rows: list[dict[str, Any]], c: SupabaseClient | None = None) -> None:
    """Store list rows (by workspace, kind and key)."""
    _client(c).upsert(LIST, rows, "workspace_id,kind,key")


def settings(workspace_id: str, c: SupabaseClient | None = None) -> dict[str, dict[str, Any]]:
    """The stored settings by key (lead_times, days_off, and `lists`, whose version guards a Lists
    save), each {value, version, updated_by}. Empty, and logged, while the table is missing."""
    rows = _quietly(
        "settings",
        lambda: (
            _client(c)
            .select(
                SETTING,
                [
                    ("select", "key,value,version,updated_by"),
                    ("workspace_id", f"eq.{workspace_id}"),
                ],
            )
            .rows
        ),
    )
    return {str(r["key"]): r for r in rows}


def claim_lists(workspace_id: str, version: int, by: str, c: SupabaseClient | None = None) -> bool:
    """Claim a Lists save: raise the `lists` version by one only while it is still `version`, in
    one step. False when someone saved the lists first. The row is made on the first save."""
    cl = _client(c)
    if version == 0:
        try:
            cl.insert(SETTING, {"workspace_id": workspace_id, "key": "lists", "value": {}})
        except SupabaseError as e:
            if e.state != "conflict":
                raise
    rows = cl.update_returning(
        SETTING,
        [
            ("workspace_id", f"eq.{workspace_id}"),
            ("key", "eq.lists"),
            ("version", f"eq.{version}"),
        ],
        {"version": version + 1, "updated_by": by, "updated_at": now_iso()},
    )
    return bool(rows)


def save_setting(
    workspace_id: str, key: str, value: Any, by: str, c: SupabaseClient | None = None
) -> None:
    """Store one setting."""
    row = {
        "workspace_id": workspace_id,
        "key": key,
        "value": value,
        "updated_by": by,
        "updated_at": now_iso(),
    }
    _client(c).upsert(SETTING, [row], "workspace_id,key")


def save_setting_once(workspace_id: str, key: str, value: Any, version: int, by: str) -> bool:
    """Store one setting only while nobody saved it since `version` was read (0 = never saved), in
    one step. False when someone was first."""
    row = {"value": value, "version": version + 1, "updated_by": by, "updated_at": now_iso()}
    mine = {"workspace_id": workspace_id, "key": key}
    if version:
        filters = [(k, f"eq.{v}") for k, v in {**mine, "version": version}.items()]
        return bool(_client(None).update_returning(SETTING, filters, row))
    try:
        _client(None).insert(SETTING, {**mine, **row})
    except SupabaseError as e:
        if e.state != "conflict":
            raise
        return False
    return True


# ------------------------------------------------------------------------------------------ history
def add_history(
    workspace_id: str,
    entity: str,
    entity_id: str,
    change: dict[str, Any],
    by: str,
    note: str | None = None,
    c: SupabaseClient | None = None,
) -> None:
    """One history line: who changed what, with an optional note."""
    row = {
        "workspace_id": workspace_id,
        "entity": entity,
        "entity_id": entity_id,
        "change": change,
        "note": note,
        "by_user": by,
    }
    _client(c).insert(HISTORY, row)


def history(entity_ids: list[str], c: SupabaseClient | None = None) -> list[dict[str, Any]]:
    """The newest 50 history lines of these posts or ideas (a post's step lines carry its id)."""
    return (
        _client(c)
        .select(
            HISTORY,
            [
                ("select", "entity,entity_id,change,note,by_user,at"),
                ("entity_id", f"in.({','.join(entity_ids)})"),
                ("order", "at.desc"),
            ],
            limit=50,
        )
        .rows
    )


# ------------------------------------------------------------------------------------------ people
def team(workspace_id: str) -> list[dict[str, Any]]:
    """The people of Settings → Team: {"id", "name", "active"}. Empty, and logged, when the sign-in
    table is not set up here or does not answer (owners then pick nobody; nothing else breaks)."""
    from ..seo import accounts_store
    from ..seo.config import config

    if not (config.identity_url and config.identity_secret_key):
        log.info("Instagram: the sign-in table is not set up here, so no team list.")
        return []
    params = {
        "select": "id,name,is_active",
        "order": "name.asc",
        "workspace_id": f"eq.{workspace_id}",
    }
    try:
        rows = accounts_store.read_rows("auth", params)
    except accounts_store.SignInTableError as exc:
        log.warning("Instagram: could not read the team (%s).", exc)
        return []
    return [
        {"id": str(r["id"]), "name": str(r.get("name") or ""), "active": bool(r.get("is_active"))}
        for r in rows
        if r.get("id")
    ]


def _quietly(what: str, read: Any) -> list[dict[str, Any]]:
    try:
        rows: list[dict[str, Any]] = read()
        return rows
    except SupabaseError as e:
        if e.state != "schema_missing":
            raise
        log.warning("Instagram %s: table missing, starting values used (%s).", what, e.code)
        return []

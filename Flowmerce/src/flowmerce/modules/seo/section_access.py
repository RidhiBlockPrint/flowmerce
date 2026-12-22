"""Hidden / View only / Full per section: which section an API address belongs to, and
whether a person may use it.

Owner, 11 Dec 2026: access must be customisable per person, e.g. the Meta Ads team with Ads
in full and Shipping view only, the Shipping team with Shipping in full and nothing else.
The levels come from the database (each person's named role, `flowmerce.access_role.section_levels`,
read by accounts.py); this file only reads them. Design: docs/decisions/0012-supabase-sign-in.md,
addition of 2026-12-11, and docs/decisions/0014-flowmerce-own-sign-in.md.

The server is the lock. Every /api address belongs to one entry in ADDRESS_SECTIONS; an
address that is in none is refused to everyone but owners and admins (fail closed), so a new
module stays closed until it is added there.
  * hidden: refused, reading included;
  * view:   reading only, every change refused;
  * full:   allowed, and the route's own permission check still applies (permissions.py).
Settings addresses are for owners and admins only. People without per-person access (the
owner's own computer, the earlier local accounts) are not affected.

Errors: a refusal is returned as a sentence for the person (app.py answers 403 with it).
Levels the database sends that this version does not know count as hidden, never as more
than was given.
"""

from __future__ import annotations

from typing import Any

# The sections, as flowmerce.access_sections() lists them in the database. A new section is
# one entry here and one there.
# "creators" is Creative > My creatives alone (owner, 14 Dec 2026): editors and designers get their
# ads' figures without the rest of Creative, whose pages show money.
# "instagram" is the Instagram module (owner, 17 Dec 2026; docs/plans/instagram-calendar.md).
SECTIONS = ("home", "seo", "shipping", "cro", "ads", "creative", "creators", "instagram")
SECTION_LABELS = {
    "home": "Home",
    "seo": "SEO & Blog",
    "shipping": "Shipping",
    "cro": "CRO",
    "ads": "Ads",
    "creative": "Creative Strategist",
    "creators": "Creative · My creatives",
    "instagram": "Instagram",
}
# A section that a wider one also opens, at the wider one's level when that is higher: people with
# Creative see My creatives too.
ALSO_OPENED_BY = {"creators": "creative"}
HIDDEN, VIEW, FULL = "hidden", "view", "full"
LEVELS = (HIDDEN, VIEW, FULL)
READ_METHODS = ("GET", "HEAD", "OPTIONS")

# Any signed-in person: signing in and out, the brand list, combined reads (each part checked).
OPEN = "open"
SETTINGS = "settings"  # owners and admins only

# /api address -> the section it belongs to. The first matching prefix wins; a prefix
# matches itself and everything below it.
ADDRESS_SECTIONS: tuple[tuple[str, str], ...] = (
    ("/api/auth", OPEN),
    # Each part of a combined read goes through this check again with its own address.
    ("/api/batch", OPEN),
    # The brand switch and product pickers; changing a brand needs integrations:manage.
    ("/api/brands", OPEN),
    # The workflow webhook checks its own secret and acts as no person.
    ("/api/hooks", OPEN),
    # A creator's private address link: called by the frontend gate only, acts as no person.
    ("/api/gift-address", OPEN),
    # Home's figures; Home leaves out the sections a person cannot open (api.py home_data).
    ("/api/home", "home"),
    ("/api/shipping", "shipping"),
    ("/api/cro", "cro"),
    ("/api/ads", "ads"),
    # Before /api/creative: the first matching prefix wins.
    ("/api/creative/creators", "creators"),
    # To make shows no money either (owner, 22 Dec 2026): open to everyone with My creatives.
    ("/api/creative/board", "creators"),
    ("/api/creative", "creative"),
    ("/api/instagram", "instagram"),
    ("/api/admin", SETTINGS),
    ("/api/audit", SETTINGS),
    # The audit log as a workbook. The other exports are SEO & Blog's (/api/data below), but
    # this one lists everyone's email and every Settings change, so it stays with Settings
    # (found by review, 11 Dec 2026).
    ("/api/data/export/audit", SETTINGS),
    ("/api/integrations", SETTINGS),
    ("/api/users", SETTINGS),
    # SEO & Blog
    ("/api/ai", "seo"),
    ("/api/analytics", "seo"),
    ("/api/articles", "seo"),
    ("/api/automation", "seo"),
    ("/api/autopilot", "seo"),
    ("/api/blog", "seo"),
    ("/api/calendar", "seo"),
    ("/api/data", "seo"),  # workbook import and article exports
    ("/api/dropbox", "seo"),
    ("/api/image-prompts", "seo"),
    ("/api/images", "seo"),
    ("/api/keyword-file", "seo"),
    ("/api/keywords", "seo"),
    ("/api/learning", "seo"),
    ("/api/overview", "seo"),
    ("/api/publish-requests", "seo"),
    ("/api/publishing", "seo"),
    ("/api/tasks", "seo"),  # the frame's task list: SEO & Blog work only
    ("/api/topics", "seo"),
)


def section_of(path: str) -> str | None:
    """The section an /api address belongs to, OPEN or SETTINGS; None when it belongs to
    none (refused)."""
    for prefix, section in ADDRESS_SECTIONS:
        if path == prefix or path.startswith(prefix + "/"):
            return section
    return None


def levels_from_access_row(row: dict[str, Any], db_role: str) -> dict[str, str]:
    """Every section's level from a person's named role (`section_levels`). Owners and admins
    have every section in full; a section the role leaves out, or a row without levels, is hidden.

    The older fallback for rows without `section_levels` (each listed section full, from the
    Supabase sign-in's view before access_roles.sql) was removed on 2026-12-16 (owner): the only
    caller, accounts.access_of, always sends the levels."""
    if db_role in ("owner", "admin"):
        return dict.fromkeys(SECTIONS, FULL)
    given = row.get("section_levels") if isinstance(row.get("section_levels"), dict) else {}
    return widened({s: given[s] if given.get(s) in LEVELS else HIDDEN for s in SECTIONS})


def widened(levels: dict[str, str]) -> dict[str, str]:
    """The levels with each ALSO_OPENED_BY section raised to its wider section's level."""
    out = dict(levels)
    for part, whole in ALSO_OPENED_BY.items():
        if LEVELS.index(out.get(whole, HIDDEN)) > LEVELS.index(out.get(part, HIDDEN)):
            out[part] = out[whole]
    return out


def team_sections() -> tuple[str, ...]:
    """The sections Settings → Team lists and saves a level for: My creatives only while
    CREATIVE_CREATORS is on, and Instagram only while INSTAGRAM_CALENDAR is on, because the
    database refuses their levels until new-database-sql/access_creators_section.sql and
    access_instagram_section.sql have run (run each before its switch)."""
    from ..creative.config import creators_on
    from ..instagram.config import calendar_on

    switched_off = {s for s, is_on in (("creators", creators_on), ("instagram", calendar_on))
                    if not is_on()}
    return tuple(s for s in SECTIONS if s not in switched_off)


def flowmerce_role(db_role: str, levels: dict[str, str]) -> str:
    """The Flowmerce role whose permissions apply (permissions.py).

    Owners and admins are Admin. Everyone else's role follows their SEO & Blog level, because
    SEO & Blog routes are the ones that ask for more than "view": full there is SEO Manager,
    anything less is Viewer. One exception outside SEO & Blog, open for the owner to decide:
    switching Creative's weekly agent (PATCH /api/creative/agent, it spends Claude money) asks
    for "workflow:run", so only a person with SEO & Blog at full may do it.
    (Owner's choice A, 11 Dec 2026: team members are "viewer" in the database itself, so their
    database role says nothing about what they may change in Flowmerce.)"""
    if db_role in ("owner", "admin"):
        return "admin"
    return "seo_manager" if levels.get("seo") == FULL else "viewer"


def open_sections(levels: dict[str, str]) -> list[str]:
    """The sections a person may open at all (view or full), in menu order."""
    return [s for s in SECTIONS if levels.get(s, HIDDEN) != HIDDEN]


def can_open(access: dict[str, Any] | None, section: str) -> bool:
    """Whether this access may read a section. No Supabase access (local operator, local
    accounts) opens everything."""
    return access is None or access.get("levels", {}).get(section, HIDDEN) != HIDDEN


def refusal(access: dict[str, Any] | None, method: str, path: str) -> str | None:
    """Why this access rules out this call, as a sentence for the person, or None when it may
    go ahead."""
    if access is None:
        return None
    section = section_of(path)
    if section == OPEN:
        return None
    if access["role"] == "admin":
        return None  # owners and admins: everything, Settings and unlisted addresses included
    if section == SETTINGS:
        return "Only owners and admins can open Settings."
    if section is None:
        return (
            "This part of Flowmerce has not been given a section yet, "
            "so only owners and admins can use it."
        )
    # A session saved before levels existed has none: hidden until it is read again.
    level = access.get("levels", {}).get(section, HIDDEN)
    label = SECTION_LABELS[section]
    if level == HIDDEN:
        return (
            f"You have not been given the {label} section. "
            "Ask the owner to add it to your access if you need it."
        )
    if level == VIEW and method.upper() not in READ_METHODS:
        return (
            f"You can look at {label} but not change it. "
            "Ask the owner for full access if you need to."
        )
    return None

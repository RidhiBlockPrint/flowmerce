"""Settings → Team for the online workspace (owner, 11 Dec 2026): named
roles with a level per section (Hidden / View only / Full), the workspace's people with their role,
stores and on/off switch, and each person's own sign-in with a generated password shown once.

Only owners and admins get here (users:manage, and Settings in section_access.py). Rules kept here:
  * a team member gets a named role and is "member" in the table (choice A, ADR 0012); the other
    choice is Admin; the owner's own access is not changed on this page;
  * nobody changes their own access, switches themself off or deletes themself, and one active owner
    or admin remains;
  * owners and admins add and delete people (owner, 31 Dec 2026). A deleted person is signed out,
    leaves this page for good and their email can be added again; their name stays on past work
    (team_accounts.remove_person);
  * a role still given to someone cannot be deleted.
The calls are in team_accounts.py, on Flowmerce's own sign-in table (owner, 12 Dec 2026; ADR 0014):
a person and their sign-in are one row, added in one step, and every sign-in is Flowmerce's own,
so any of them may be reset here. (The Supabase Auth version, team_supabase.py, was removed on
14 Dec 2026.)

Errors: every save fails loudly with a sentence naming the person or role and what to do next.
A person whose stores cannot be saved after they were added exists with no store, and the message
says so. A change applies to that person at their next request (recheck_soon); a password reset
signs them out of Flowmerce.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Request

from . import accounts, auth, team_accounts
from .api import JSONBody
from .audit import audit
from .section_access import (
    HIDDEN,
    LEVELS,
    SECTION_LABELS,
    open_sections,
    team_sections,
)
from .util import HttpError, s

log = logging.getLogger(__name__)
team = APIRouter(prefix="/api/users/team")

ADMIN = "admin"
ALL_STORES = "all"
PERSON_NAME_MAX = 120
ROLE_NAME_MAX = 60
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ERRORS = {
    "unavailable": (
        503,
        "Supabase did not answer, so Flowmerce could not {what}. "
        "Reload the page to see what was saved, then try again.",
    ),
    "refused": (
        403,
        "The database did not let Flowmerce {what}. Only owners and admins can change the team.",
    ),
    # A change the database's rules refuse also comes back with no rows, so both are named.
    "missing": (
        404,
        "Flowmerce could not {what}: it is no longer there, or the database did not allow it. "
        "Reload the page.",
    ),
    "conflict": (409, "Flowmerce could not {what}: that name or email is already in use."),
}


@dataclass(frozen=True)
class Admin:
    """The owner or admin making the change. `user_id` is their sign-in id, sent with every change
    as the actor the table's history names."""

    user: dict[str, Any]
    user_id: str
    workspace_id: str


# ---------------- the page ----------------


@team.get("")
def team_page(request: Request) -> dict[str, Any]:
    """Everything Settings → Team shows, in one request."""
    a = signed_in_admin(request)
    with table_errors("read the team"):
        people = team_accounts.list_people(a.user_id, a.workspace_id)
        roles = team_accounts.list_roles(a.user_id, a.workspace_id)
        stores = team_accounts.list_stores(a.user_id, a.workspace_id)
        store_access = team_accounts.list_store_access(a.user_id, a.workspace_id)
    return team_view(people, roles, stores, store_access, you=a.user_id)


def team_view(
    people: list[dict[str, Any]],
    roles: list[dict[str, Any]],
    stores: list[dict[str, Any]],
    store_access: list[dict[str, Any]],
    *,
    you: str,
) -> dict[str, Any]:
    """The rows as the Team screen shows them."""
    holders = Counter(str(p.get("access_role_id")) for p in people if p.get("access_role_id"))
    role_names = {str(r["id"]): str(r["name"]) for r in roles}
    stores_of: dict[str, list[str]] = {}
    for row in store_access:
        stores_of.setdefault(str(row["user_id"]), []).append(str(row["store_id"]))
    return {
        "sections": [{"key": k, "label": SECTION_LABELS[k]} for k in team_sections()],
        "roles": [
            {
                "id": str(r["id"]),
                "name": str(r["name"]),
                "levels": role_levels(r),
                "people": holders[str(r["id"])],
            }
            for r in roles
        ],
        "stores": [
            {"id": str(x["id"]), "code": str(x["code"]), "name": str(x["name"])} for x in stores
        ],
        "people": [
            person_view(p, role_names, stores_of.get(str(p["user_id"]), []), you) for p in people
        ],
    }


def person_view(
    p: dict[str, Any], role_names: dict[str, str], store_ids: list[str], you: str
) -> dict[str, Any]:
    role, named = str(p.get("role")), str(p.get("access_role_id") or "")
    if role in ("owner", ADMIN):
        access, label = role, role.title()
    else:
        access, label = (
            (named, role_names.get(named, "Unknown role")) if named else ("", "No role yet")
        )
    return {
        "id": str(p["user_id"]),
        "name": str(p.get("display_name") or ""),
        "access": access,
        "accessLabel": label,
        "active": bool(p.get("is_active")),
        "allStores": bool(p.get("all_stores")),
        "storeIds": sorted(store_ids),
        "you": str(p["user_id"]) == you,
    }


def role_levels(row: dict[str, Any]) -> dict[str, str]:
    given = row.get("section_levels") if isinstance(row.get("section_levels"), dict) else {}
    return {k: given[k] if given.get(k) in LEVELS else HIDDEN for k in team_sections()}


# ---------------- roles ----------------


@team.post("/roles")
def add_role(request: Request, body: dict = JSONBody) -> dict[str, Any]:
    a = signed_in_admin(request)
    name, levels = role_name(body.get("name")), levels_from(body.get("levels"))
    with table_errors(
        f"save the role {name}",
        conflict=f"There is already a role called {name}. Choose another name.",
    ):
        row = team_accounts.add_role(
            a.user_id, {"workspace_id": a.workspace_id, "name": name, "section_levels": levels}
        )
    audit(
        a.user,
        "team.role.add",
        "access_role",
        str(row["id"]),
        summary=f"{name}: {levels_summary(levels)}",
    )
    return {"id": str(row["id"])}


@team.patch("/roles/{role_id}")
def change_role(role_id: str, request: Request, body: dict = JSONBody) -> dict[str, Any]:
    a = signed_in_admin(request)
    changes: dict[str, Any] = {}
    if "name" in body:
        changes["name"] = role_name(body["name"])
    if "levels" in body:
        changes["section_levels"] = levels_from(body["levels"])
    if not changes:
        raise HttpError(400, "Nothing to change.")
    label = changes.get("name", "this role")
    with table_errors(
        f"save the role {label}",
        conflict=f"There is already a role called {label}. Choose another name.",
    ):
        row = team_accounts.change_role(a.user_id, a.workspace_id, role_id, changes)
        holders = team_accounts.set_sections_of_role_holders(
            a.user_id, a.workspace_id, role_id, open_sections(role_levels(row))
        )
    for person in holders:
        recheck_soon(str(person["user_id"]))
    audit(
        a.user,
        "team.role.change",
        "access_role",
        role_id,
        summary=f"{row['name']}: {levels_summary(role_levels(row))}; {len(holders)} people",
    )
    return {"ok": True}


@team.delete("/roles/{role_id}")
def remove_role(role_id: str, request: Request) -> dict[str, Any]:
    a = signed_in_admin(request)
    with table_errors("read the team"):
        held = [
            p
            for p in team_accounts.list_people(a.user_id, a.workspace_id)
            if str(p.get("access_role_id")) == role_id
        ]
    if held:
        who = "1 person still has" if len(held) == 1 else f"{len(held)} people still have"
        raise HttpError(409, f"{who} this role. Give them another role first.", "role_in_use")
    with table_errors(
        "delete this role", conflict="Someone was given this role just now. Reload the page."
    ):
        team_accounts.remove_role(a.user_id, a.workspace_id, role_id)
    audit(a.user, "team.role.remove", "access_role", role_id)
    return {"ok": True}


# ---------------- people ----------------


@team.post("/people")
def add_person(request: Request, body: dict = JSONBody) -> dict[str, Any]:
    a = signed_in_admin(request)
    name, email, password = (
        person_name(body.get("name")),
        email_of(body.get("email")),
        password_of(body.get("password")),
    )
    with table_errors("read the team"):
        roles, stores = (
            team_accounts.list_roles(a.user_id, a.workspace_id),
            team_accounts.list_stores(a.user_id, a.workspace_id),
        )
    access, store_ids = (
        access_columns(body.get("access"), roles),
        chosen_stores(body.get("stores", ALL_STORES), stores),
    )
    row = {
        "workspace_id": a.workspace_id,
        "display_name": name,
        "is_active": True,
        "all_stores": store_ids is None,
        **access,
    }
    new = NewPerson(name=name, email=email, password=password, row=row, store_ids=store_ids)
    user_id = add_own_person(a, new)
    audit(
        a.user,
        "team.person.add",
        "member",
        user_id,
        summary=f"{name} <{email}>: {access_label(access, roles)}",
    )
    return {"id": user_id, "email": email}


@dataclass(frozen=True)
class NewPerson:
    """Who "Add person" adds: the checked form, `row` in the shape team_accounts.py takes."""

    name: str
    email: str
    password: str
    row: dict[str, Any]
    store_ids: list[str] | None


def add_own_person(a: Admin, new: NewPerson) -> str:
    """One row in Flowmerce's own sign-in table (team_accounts.py); then the picked stores. When
    the stores cannot be saved the person exists and sees no store: the message says so."""
    unsure = (
        f"Supabase did not answer while adding {new.name}, so they may or may not be saved. "
        "Reload the page and look for them before adding them again."
    )
    with table_errors(
        f"add {new.name}",
        conflict=f"{new.email} is already on the team. Look for them in the list.",
        unavailable=unsure,
    ):
        added = team_accounts.add_person(
            a.user_id, new.row, new.email, auth.hash_password(new.password)
        )
    user_id = str(added["user_id"])
    if new.store_ids is not None:
        with table_errors(f"save {new.name}'s stores (they were added, with no store yet)"):
            team_accounts.set_person_stores(a.user_id, a.workspace_id, user_id, new.store_ids)
    return user_id


@team.patch("/people/{user_id}")
def change_person(user_id: str, request: Request, body: dict = JSONBody) -> dict[str, Any]:
    a = signed_in_admin(request)
    with table_errors("read the team"):
        people, roles, stores = (
            team_accounts.list_people(a.user_id, a.workspace_id),
            team_accounts.list_roles(a.user_id, a.workspace_id),
            team_accounts.list_stores(a.user_id, a.workspace_id),
        )
    target = person_in(people, user_id)
    changes = person_changes(target, body, roles=roles, people=people, you=a.user_id)
    store_ids = chosen_stores(body["stores"], stores) if "stores" in body else None
    if "stores" in body:
        changes["all_stores"] = store_ids is None
    if not changes:
        raise HttpError(400, "Nothing to change.")
    who = str(target.get("display_name") or "this person")
    with table_errors(f"save {who}"):
        team_accounts.change_person(a.user_id, a.workspace_id, user_id, changes)
    if "stores" in body:
        # Old stores are cleared first (set_person_stores), so a failure here leaves no store.
        with table_errors(f"save {who}'s stores ({who} sees no store until they are saved)"):
            team_accounts.set_person_stores(a.user_id, a.workspace_id, user_id, store_ids or [])
    recheck_soon(user_id)
    audit(
        a.user,
        "team.person.change",
        "member",
        user_id,
        summary=f"{who}: {', '.join(sorted(changes))}",
    )
    return {"ok": True}


@team.delete("/people/{user_id}")
def delete_person(user_id: str, request: Request) -> dict[str, Any]:
    a = signed_in_admin(request)
    with table_errors("read the team"):
        people = team_accounts.list_people(a.user_id, a.workspace_id)
    target = person_in(people, user_id)
    check_may_delete(target, people, you=a.user_id)
    who = str(target.get("display_name") or "this person")
    try:
        with table_errors(f"delete {who}"):
            team_accounts.remove_person(a.user_id, a.workspace_id, user_id)
    except HttpError:
        # The answer can get lost after the table took the change; a second Delete would then find
        # nobody. So look again, and finish the job if the person is gone.
        if still_on_the_team(a, user_id):
            raise
    accounts.forget(user_id, str(target["email"]))
    audit(a.user, "team.person.delete", "member", user_id, summary=f"{who} <{target['email']}>")
    return {"ok": True}


@team.post("/people/{user_id}/password")
def reset_password(user_id: str, request: Request, body: dict = JSONBody) -> dict[str, Any]:
    a = signed_in_admin(request)
    password = password_of(body.get("password"))
    with table_errors("read the team"):
        target = person_in(team_accounts.list_people(a.user_id, a.workspace_id), user_id)
    who = str(target.get("display_name") or "this person")
    if user_id == a.user_id or target.get("role") == "owner":
        raise HttpError(
            409,
            f"{who} changes their own password from the account menu (bottom left).",
            "own_password",
        )
    if target.get("role") == ADMIN and not is_owner(a):
        raise HttpError(
            409, f"{who} is an admin: only the owner resets an admin's password.", "admin_password"
        )
    email = reset_own_password(a, user_id, who, password)
    audit(
        a.user,
        "team.person.password",
        "member",
        user_id,
        summary=f"{who}: password reset, signed out",
    )
    return {"email": email}


def reset_own_password(a: Admin, user_id: str, who: str, password: str) -> str:
    """Every sign-in in Flowmerce's own table is Flowmerce's: the new password works straight away
    and the person is signed out everywhere now. Their email."""
    at = accounts.stamp(datetime.now(UTC))
    with table_errors(f"reset {who}'s password"):
        email = team_accounts.reset_password(a.user_id, user_id, auth.hash_password(password), at)
    accounts.end_all_for(user_id)
    return email


# ---------------- rules ----------------


def person_changes(
    target: dict[str, Any],
    body: dict[str, Any],
    *,
    roles: list[dict[str, Any]],
    people: list[dict[str, Any]],
    you: str,
) -> dict[str, Any]:
    """The workspace-row changes this body asks for, after every rule above; HttpError when one
    says no."""
    who = str(target.get("display_name") or "this person")
    is_you = str(target["user_id"]) == you
    if target.get("role") == "owner" and {"access", "active", "stores"} & body.keys():
        raise HttpError(
            409, f"{who} is the owner: their access is not changed on this page.", "owner"
        )
    changes: dict[str, Any] = {}
    if "name" in body:
        changes["display_name"] = person_name(body["name"])
    if "access" in body:
        if is_you:
            raise HttpError(
                409, "You cannot change your own access. Ask another owner or admin.", "own_access"
            )
        changes.update(access_columns(body["access"], roles))
    if "active" in body:
        if is_you and not body["active"]:
            raise HttpError(409, "You cannot switch yourself off.", "own_access")
        changes["is_active"] = bool(body["active"])
    if not keeps_an_admin(people, str(target["user_id"]), changes):
        raise HttpError(
            409,
            f"{who} is the last active owner or admin. Make someone else an admin first.",
            "last_admin",
        )
    return changes


def still_on_the_team(a: Admin, user_id: str) -> bool:
    with table_errors("read the team"):
        people = team_accounts.list_people(a.user_id, a.workspace_id)
    return any(str(p["user_id"]) == user_id for p in people)


def check_may_delete(target: dict[str, Any], people: list[dict[str, Any]], *, you: str) -> None:
    """HttpError when this person cannot be deleted by the owner or admin asking."""
    who = str(target.get("display_name") or "this person")
    if target.get("role") == "owner":
        raise HttpError(409, f"{who} is the owner and cannot be deleted.", "owner")
    if str(target["user_id"]) == you:
        raise HttpError(
            409, "You cannot delete yourself. Ask another owner or admin.", "own_access"
        )
    if not keeps_an_admin(people, str(target["user_id"]), {"is_active": False}):
        raise HttpError(
            409,
            f"{who} is the last active owner or admin. Make someone else an admin first.",
            "last_admin",
        )


def keeps_an_admin(people: list[dict[str, Any]], user_id: str, changes: dict[str, Any]) -> bool:
    """Whether at least one active owner or admin remains after these changes to this person."""
    after = [{**p, **changes} if str(p["user_id"]) == user_id else p for p in people]
    return any(p.get("role") in ("owner", ADMIN) and p.get("is_active") for p in after)


def access_columns(choice: object, roles: list[dict[str, Any]]) -> dict[str, Any]:
    """The workspace-row columns for "Admin" or a named role. A named role makes the person
    "viewer" in
    the database (choice A) and keeps `sections` in step with the role's open sections."""
    if choice == ADMIN:
        return {"role": ADMIN, "access_role_id": None, "sections": list(team_sections())}
    role = next((r for r in roles if str(r["id"]) == choice), None)
    if role is None:
        raise HttpError(400, "Choose a role for this person.")
    return {
        "role": "viewer",
        "access_role_id": str(role["id"]),
        "sections": open_sections(role_levels(role)),
    }


def chosen_stores(raw: object, stores: list[dict[str, Any]]) -> list[str] | None:
    """None for all stores (today's and any added later), otherwise the chosen store ids."""
    if raw == ALL_STORES:
        return None
    known = {str(x["id"]) for x in stores}
    if not isinstance(raw, list) or not raw or not {str(x) for x in raw} <= known:
        raise HttpError(400, "Choose at least one store, or All stores.")
    return sorted({str(x) for x in raw})


def levels_from(raw: object) -> dict[str, str]:
    """A level for every section; a section left out is hidden."""
    if (
        not isinstance(raw, dict)
        or not set(raw) <= set(team_sections())
        or not set(raw.values()) <= set(LEVELS)
    ):
        raise HttpError(400, "Give each section Hidden, View only or Full.")
    return {k: str(raw.get(k, HIDDEN)) for k in team_sections()}


def role_name(raw: object) -> str:
    name = s(raw, ROLE_NAME_MAX + 1).strip()
    if not name or len(name) > ROLE_NAME_MAX:
        raise HttpError(400, f"Give the role a name of up to {ROLE_NAME_MAX} characters.")
    return name


def person_name(raw: object) -> str:
    name = s(raw, PERSON_NAME_MAX).strip()
    if not name:
        raise HttpError(400, "Enter a name.")
    return name


def email_of(raw: object) -> str:
    email = s(raw, 200).strip().lower()
    if not EMAIL.match(email):
        raise HttpError(400, "Enter a valid email.")
    return email


def password_of(raw: object) -> str:
    problem = auth.validate_password(raw)
    if problem:
        raise HttpError(400, problem)
    return str(raw)


def person_in(people: list[dict[str, Any]], user_id: str) -> dict[str, Any]:
    found = next((p for p in people if str(p["user_id"]) == user_id), None)
    if found is None:
        raise HttpError(404, "That person is no longer in the workspace. Reload the page.")
    return found


def levels_summary(levels: dict[str, str]) -> str:
    given = [f"{SECTION_LABELS[k]} {v}" for k, v in levels.items() if v != HIDDEN]
    return ", ".join(given) or "nothing"


def access_label(access: dict[str, Any], roles: list[dict[str, Any]]) -> str:
    if access["role"] == ADMIN:
        return "Admin"
    return next((str(r["name"]) for r in roles if str(r["id"]) == access["access_role_id"]), "role")


# ---------------- sign-in and table errors ----------------


def recheck_soon(user_id: str) -> None:
    """The person's access is read again at their next click."""
    accounts.recheck_soon(user_id)


def is_owner(a: Admin) -> bool:
    access = a.user.get("access") or {}
    return access.get("db_role") == "owner"


def signed_in_admin(request: Request) -> Admin:
    """The owner or admin calling, with their sign-in id. Only in the online workspace, where each
    person signs in."""
    user = auth.require_perm(request, "users:manage")
    access = user.get("access")
    if not accounts.enabled() or not access:
        raise HttpError(
            409,
            "The team is managed here only in the online workspace, where each person signs in.",
            "not_online",
        )
    auth_id = str(access.get("auth_id") or "")
    if not auth_id:  # a session started before sessions carried the sign-in id
        raise HttpError(401, "Your sign-in has run out. Sign in again.")
    return Admin(user=user, user_id=auth_id, workspace_id=str(access["workspace_id"]))


@contextmanager
def table_errors(
    what: str, *, conflict: str | None = None, unavailable: str | None = None
) -> Iterator[None]:
    """Turn a Supabase failure inside this block into a message for the person; `conflict` and
    `unavailable` replace the usual sentence for those two."""
    try:
        yield
    except team_accounts.TeamError as e:
        if e.code == "conflict" and conflict:
            raise HttpError(409, conflict, "conflict") from e
        if e.code == "unavailable" and unavailable:
            log.warning("Team: a Supabase call failed (%s: %s)", e.code, e)
            raise HttpError(503, unavailable, "unavailable") from e
        raise http_error(e, what) from e


def http_error(e: team_accounts.TeamError, what: str) -> HttpError:
    status, text = ERRORS.get(e.code, ERRORS["unavailable"])
    log.warning("Team: a Supabase call failed (%s: %s)", e.code, e)  # no names: `what` may hold one
    return HttpError(status, text.format(what=what), e.code)

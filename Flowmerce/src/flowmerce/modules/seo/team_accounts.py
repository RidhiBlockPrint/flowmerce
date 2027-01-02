"""Every call Settings → Team makes (owner, 12 Dec 2026; ADR 0014): people in `flowmerce.auth`
and their stores in `auth_store`, the workspace's named roles (`access_role`) and stores (`store`).

A person comes back in the shape team.py's rules read: `user_id` is their sign-in id,
`display_name` their name, and the role "viewer" that team.py gives a person with a named role is
stored as "member".
`actor` is the sign-in id of the owner or admin making the change; it goes to the database's own
history with every change (accounts_store.change_rows).

Errors: every call raises TeamError with one of team.py's codes: "conflict" (an email or
role name already in use, or a role still given to someone), "refused" (the key was turned down),
"missing" (nothing was changed) and "unavailable" (no answer, or one Flowmerce cannot use).
Reads are tried three times; changes once (accounts_store).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from . import accounts_store as store
from .accounts_store import SignInTableError

PEOPLE = "id,name,email,role,is_active,all_stores,access_role_id"
TEAM_ROLE, STORED_ROLE = "viewer", "member"  # team.py's word for a named-role person -> the table's


class TeamError(Exception):
    """code: conflict | refused | missing | unavailable (team.py turns each into a message)."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


# ---------------- reading ----------------


def list_people(actor: str, workspace_id: str) -> list[dict[str, Any]]:
    """Everyone on the team, switched off or not; deleted people are left out."""
    with _as_team_errors():
        rows = store.read_rows("auth", {"select": PEOPLE, "order": "name.asc", **_in(workspace_id)})
    return [_as_team_row(r) for r in rows if not store.is_deleted(r)]


def list_roles(actor: str, workspace_id: str) -> list[dict[str, Any]]:
    params = {"select": "id,name,section_levels", "order": "name.asc", **_in(workspace_id)}
    with _as_team_errors():
        return store.read_rows("access_role", params)


def list_stores(actor: str, workspace_id: str) -> list[dict[str, Any]]:
    params = {"select": "id,code,name", "order": "code.asc", **_in(workspace_id)}
    with _as_team_errors():
        return store.read_rows("store", params)


def list_store_access(actor: str, workspace_id: str) -> list[dict[str, Any]]:
    """One row per person and store they were picked for (people who do not see all stores).
    auth_store has no workspace column; team.py matches the rows to this workspace's people."""
    with _as_team_errors():
        rows = store.read_rows("auth_store", {"select": "auth_id,store_id"})
    return [{"user_id": r["auth_id"], "store_id": r["store_id"]} for r in rows]


# ---------------- roles ----------------


def add_role(actor: str, row: dict[str, Any]) -> dict[str, Any]:
    with _as_team_errors():
        return _one(store.change_rows("POST", "access_role", json=row, actor=actor))


# The secret key passes the database's row rules, so every role change names the workspace itself:
# a role id from another workspace matches no row and answers "missing" (reviewer, 12 Dec 2026).


def change_role(
    actor: str, workspace_id: str, role_id: str, changes: dict[str, Any]
) -> dict[str, Any]:
    params = {"id": f"eq.{role_id}", **_in(workspace_id)}
    with _as_team_errors():
        rows = store.change_rows("PATCH", "access_role", params=params, json=changes, actor=actor)
    return _one(rows)


def remove_role(actor: str, workspace_id: str, role_id: str) -> None:
    params = {"id": f"eq.{role_id}", **_in(workspace_id)}
    with _as_team_errors():
        _one(store.change_rows("DELETE", "access_role", params=params, actor=actor))


def set_sections_of_role_holders(
    actor: str, workspace_id: str, role_id: str, sections: list[str]
) -> list[dict[str, Any]]:
    """The people who have this role, so their sessions read it again. Nothing is copied: here a
    person's sections come from their role each time (accounts.access_of)."""
    params = {"select": "id", "access_role_id": f"eq.{role_id}", **_in(workspace_id)}
    with _as_team_errors():
        return [{"user_id": r["id"]} for r in store.read_rows("auth", params)]


# ---------------- people ----------------


def add_person(actor: str, row: dict[str, Any], email: str, password_hash: str) -> dict[str, Any]:
    """Add a person with their sign-in in one step. The password given here works straight away;
    they may change it later from the account menu (owner, 12 Dec 2026)."""
    stored = {
        **_as_stored(row),
        "email": email,
        "password_hash": password_hash,
        "must_change_password": False,
    }
    with _as_team_errors():
        return _as_team_row(_one(store.change_rows("POST", "auth", json=stored, actor=actor)))


def change_person(
    actor: str, workspace_id: str, user_id: str, changes: dict[str, Any]
) -> dict[str, Any]:
    params = {"id": f"eq.{user_id}", **_in(workspace_id)}
    with _as_team_errors():
        rows = store.change_rows(
            "PATCH", "auth", params=params, json=_as_stored(changes), actor=actor
        )
    return _as_team_row(_one(rows))


def remove_person(actor: str, workspace_id: str, user_id: str) -> None:
    """Delete a person from the team, in one change. The table never drops a row
    (flowmerce_auth.sql), and dropping it would also take their "Made by" credits, so the row keeps
    only their name: switched off, no password, no role, and an address nobody has, which frees
    their email to be added again. The table's history keeps the email they had."""
    emptied = {
        "is_active": False,
        "email": store.deleted_address(user_id),
        "password_hash": None,
        "role": STORED_ROLE,
        "access_role_id": None,
        "all_stores": False,
    }
    params = {"id": f"eq.{user_id}", **_in(workspace_id)}
    with _as_team_errors():
        _one(store.change_rows("PATCH", "auth", params=params, json=emptied, actor=actor))


def set_person_stores(actor: str, workspace_id: str, user_id: str, store_ids: list[str]) -> None:
    """Replace the stores a person who does not see all stores may see. Cleared first: if adding the
    new ones then fails, they see no store at all rather than more than they were given."""
    with _as_team_errors():
        store.change_rows("DELETE", "auth_store", params={"auth_id": f"eq.{user_id}"}, actor=actor)
        rows = [{"auth_id": user_id, "store_id": s} for s in store_ids]
        if rows:
            store.change_rows("POST", "auth_store", json=rows, actor=actor)


def reset_password(actor: str, user_id: str, password_hash: str, at: str) -> str:
    """Give a person a new password that works straight away; their email. The new
    password_changed_at signs out every session they have (accounts.py). The table's history
    records it as "password_set", naming the owner or admin who gave it as the actor."""
    changes = {
        "password_hash": password_hash,
        "must_change_password": False,
        "password_changed_at": at,
        "failed_sign_ins": 0,
        "locked_until": None,
    }
    with _as_team_errors():
        rows = store.change_rows(
            "PATCH", "auth", params={"id": f"eq.{user_id}"}, json=changes, actor=actor
        )
    return str(_one(rows)["email"])


# ---------------- shapes and errors ----------------


def _as_team_row(row: dict[str, Any]) -> dict[str, Any]:
    """A person as team.py knows people (the shape of flowmerce.member)."""
    return {
        "user_id": str(row["id"]),
        "display_name": row.get("name"),
        "role": row.get("role"),
        "is_active": row.get("is_active"),
        "all_stores": row.get("all_stores"),
        "access_role_id": row.get("access_role_id"),
        "email": row.get("email"),
    }


def _as_stored(changes: dict[str, Any]) -> dict[str, Any]:
    """team.py's columns as flowmerce.auth stores them: no copied sections, "member" for a person
    with a named role, `name` for the display name."""
    out = {k: v for k, v in changes.items() if k not in ("sections", "user_id", "display_name")}
    if "display_name" in changes:
        out["name"] = changes["display_name"]
    if out.get("role") == TEAM_ROLE:
        out["role"] = STORED_ROLE
    return out


def _in(workspace_id: str) -> dict[str, str]:
    return {"workspace_id": f"eq.{workspace_id}"}


def _one(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row a change touched; none touched means it is not there."""
    if not rows:
        raise TeamError("missing")
    return rows[0]


@contextmanager
def _as_team_errors() -> Iterator[None]:
    """The table's answer as one of team.py's error codes."""
    try:
        yield
    except SignInTableError as e:
        raise TeamError(_code_of(e), str(e)) from e


def _code_of(e: SignInTableError) -> str:
    if e.status == 409 or e.code in ("23505", "23503"):  # in use / still referred to
        return "conflict"
    if e.status in (401, 403) or e.code == "42501":
        return "refused"
    return "unavailable"

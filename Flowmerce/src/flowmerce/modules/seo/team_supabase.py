"""Every Supabase call Settings → Team makes (owner, 11 Dec 2026): the workspace's people, its named
roles and stores, and, with the project's secret key, creating a sign-in and setting a password.

Reads and changes of the `flowmerce` tables use the signed-in administrator's own token, so the
database's own rules apply (only owners and admins may change people and roles) and its audit trail
records who did it. Only the sign-in calls use the secret key (config.identity_secret_key).

Errors: every call raises IdentityError with one of these codes; team.py turns it into a message:
  * "unavailable"   Supabase did not answer or answered something unexpected: nothing was changed;
  * "refused"       the database's rules said no;
  * "expired"       the administrator's own token has run out (sign in again);
  * "conflict"      a name or email already in use, or a role still given to someone;
  * "missing"       the row is not there (or this person may not see it);
  * "weak_password" Supabase turned the password down;
  * "no_secret_key" the secret key is not in the host's settings.
Reads are tried READ_TRIES times with growing waits; changes once, because a repeat could make two.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from .config import config
from .identity import IdentityError, _client, _error_code, _send

READ_TRIES = 3
READ_FIRST_WAIT_SECONDS = 0.5  # then twice as long before each further try
RETURN_ROWS = {"Prefer": "return=representation"}
PEOPLE_COLUMNS = "user_id,display_name,role,is_active,all_stores,access_role_id"
MADE_BY, MADE_HERE = "made_by", "flowmerce"  # app_metadata mark on the sign-ins Flowmerce makes


# ---------------- the workspace's tables, as the administrator ----------------


def list_people(token: str, workspace_id: str) -> list[dict[str, Any]]:
    return _read(
        "member",
        token,
        {"select": PEOPLE_COLUMNS, "order": "display_name.asc", **_in(workspace_id)},
    )


def list_roles(token: str, workspace_id: str) -> list[dict[str, Any]]:
    params = {"select": "id,name,section_levels", "order": "name.asc", **_in(workspace_id)}
    return _read("access_role", token, params)


def list_stores(token: str, workspace_id: str) -> list[dict[str, Any]]:
    return _read(
        "store", token, {"select": "id,code,name", "order": "code.asc", **_in(workspace_id)}
    )


def list_store_access(token: str, workspace_id: str) -> list[dict[str, Any]]:
    return _read("member_store", token, {"select": "user_id,store_id", **_in(workspace_id)})


def add_role(token: str, row: dict[str, Any]) -> dict[str, Any]:
    return _one(_write("POST", "access_role", token, json=row))


def change_role(
    token: str, workspace_id: str, role_id: str, changes: dict[str, Any]
) -> dict[str, Any]:
    params = {"id": f"eq.{role_id}", **_in(workspace_id)}
    return _one(_write("PATCH", "access_role", token, params=params, json=changes))


def remove_role(token: str, workspace_id: str, role_id: str) -> None:
    params = {"id": f"eq.{role_id}", **_in(workspace_id)}
    _one(_write("DELETE", "access_role", token, params=params))


def set_sections_of_role_holders(
    token: str, workspace_id: str, role_id: str, sections: list[str]
) -> list[dict[str, Any]]:
    """Keep `member.sections` of everyone with this role in step with it (ADR 0012, addition,
    point 3).
    The rows changed: one per person who has the role."""
    return _write(
        "PATCH",
        "member",
        token,
        params={"access_role_id": f"eq.{role_id}", **_in(workspace_id)},
        json={"sections": sections},
    )


def add_person(token: str, row: dict[str, Any]) -> dict[str, Any]:
    return _one(_write("POST", "member", token, json=row))


def change_person(
    token: str, workspace_id: str, user_id: str, changes: dict[str, Any]
) -> dict[str, Any]:
    params = {"workspace_id": f"eq.{workspace_id}", "user_id": f"eq.{user_id}"}
    return _one(_write("PATCH", "member", token, params=params, json=changes))


def remove_person(token: str, workspace_id: str, user_id: str) -> None:
    """Take a person's store rows and workspace row out (store rows first: they point at the
    workspace row). Used only to undo a half-made "Add person"."""
    params = {"workspace_id": f"eq.{workspace_id}", "user_id": f"eq.{user_id}"}
    _write("DELETE", "member_store", token, params=params)
    _write("DELETE", "member", token, params=params)


def set_person_stores(token: str, workspace_id: str, user_id: str, store_ids: list[str]) -> None:
    """Replace the stores a person who does not see all stores may see. Cleared first: if adding the
    new ones then fails, they see no store at all rather than more than they were given."""
    params = {"workspace_id": f"eq.{workspace_id}", "user_id": f"eq.{user_id}"}
    _write("DELETE", "member_store", token, params=params)
    rows = [{"workspace_id": workspace_id, "user_id": user_id, "store_id": s} for s in store_ids]
    if rows:
        _write("POST", "member_store", token, json=rows)


# ---------------- sign-ins, with the secret key ----------------


def can_manage_sign_ins() -> bool:
    return bool(config.identity_secret_key)


def create_sign_in(email: str, password: str) -> str:
    """A new Supabase sign-in, confirmed (no email is sent), marked as made by Flowmerce (see
    read_sign_in). Its user id."""
    r = _as_project(
        "POST",
        "/auth/v1/admin/users",
        json={
            "email": email,
            "password": password,
            "email_confirm": True,
            "app_metadata": {MADE_BY: MADE_HERE},
        },
    )
    body = _sign_in_answer(r)
    user_id = str(body.get("id") or "")
    if not user_id:
        raise IdentityError("unavailable", "Supabase did not give the new sign-in an id.")
    return user_id


def set_sign_in_password(user_id: str, password: str) -> None:
    _sign_in_answer(
        _as_project("PUT", f"/auth/v1/admin/users/{user_id}", json={"password": password})
    )


def read_sign_in(user_id: str) -> dict[str, Any]:
    """The sign-in's email, and whether Flowmerce made it. The ERP project is shared with other
    apps: a sign-in Flowmerce did not make may be someone's way into those apps too."""
    body = _sign_in_answer(_as_project("GET", f"/auth/v1/admin/users/{user_id}"))
    meta = body.get("app_metadata") if isinstance(body.get("app_metadata"), dict) else {}
    return {"email": str(body.get("email") or ""), "made_here": meta.get(MADE_BY) == MADE_HERE}


def remove_sign_in(user_id: str) -> None:
    """Undo create_sign_in when the person could not be added to the workspace."""
    _sign_in_answer(_as_project("DELETE", f"/auth/v1/admin/users/{user_id}"))


# ---------------- helpers ----------------


def _read(table: str, token: str, params: dict[str, str]) -> list[dict[str, Any]]:
    wait = READ_FIRST_WAIT_SECONDS
    for attempt in range(1, READ_TRIES + 1):
        try:
            r = _send("GET", f"/rest/v1/{table}", token=token, schema=True, params=params)
        except IdentityError:
            if attempt == READ_TRIES:
                raise
        else:
            if r.status_code < 500 or attempt == READ_TRIES:
                return _rows(r, f"{table} read")
        time.sleep(wait)
        wait *= 2
    raise IdentityError("unavailable", f"Supabase {table} read gave no answer.")  # not reached


def _write(method: str, table: str, token: str, **kw: Any) -> list[dict[str, Any]]:
    r = _send(method, f"/rest/v1/{table}", token=token, schema=True, headers=RETURN_ROWS, **kw)
    return _rows(r, f"{table} {method}")


def _rows(r: httpx.Response, what: str) -> list[dict[str, Any]]:
    if r.status_code == 204:
        return []
    if r.status_code in (200, 201):
        try:
            body = r.json()
        except ValueError as e:
            raise IdentityError(
                "unavailable", f"Supabase {what}: an answer Flowmerce could not read."
            ) from e
        return [x for x in body if isinstance(x, dict)] if isinstance(body, list) else []
    code = _error_code(r)
    if r.status_code == 409 or code in ("23505", "23503"):  # unique name / still referred to
        raise IdentityError("conflict", code)
    if r.status_code == 401 and code != "42501":  # PGRST301 and friends: the token ran out
        raise IdentityError("expired", code)
    if r.status_code in (401, 403) or code == "42501":
        raise IdentityError("refused", code)
    raise IdentityError("unavailable", f"Supabase {what} answered {r.status_code} {code}".strip())


def _in(workspace_id: str) -> dict[str, str]:
    """Only this workspace's rows: the database would show every workspace the admin belongs to."""
    return {"workspace_id": f"eq.{workspace_id}"}


def _one(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The row a change touched. None touched: it is not there, or the database's rules hid it."""
    if not rows:
        raise IdentityError("missing")
    return rows[0]


def _as_project(method: str, path: str, **kw: Any) -> httpx.Response:
    key = config.identity_secret_key
    if not key:
        raise IdentityError("no_secret_key")
    headers = {"apikey": key, "Accept": "application/json"}
    if key.startswith(
        "eyJ"
    ):  # an older service-role key is a token and goes here too; sb_secret_ keys do not
        headers["Authorization"] = f"Bearer {key}"
    try:
        return _client().request(method, config.identity_url + path, headers=headers, **kw)
    except httpx.HTTPError as e:
        raise IdentityError("unavailable", f"Supabase did not answer ({type(e).__name__}).") from e


def _sign_in_answer(r: httpx.Response) -> dict[str, Any]:
    if r.status_code in (200, 201, 204):
        try:
            body = r.json() if r.content else {}
        except ValueError:
            body = {}
        return body if isinstance(body, dict) else {}
    code = _error_code(r)
    if code in ("email_exists", "user_already_exists"):
        raise IdentityError("conflict", code)
    if code == "weak_password":
        raise IdentityError("weak_password", code)
    if r.status_code == 404 or code == "user_not_found":
        raise IdentityError("missing", code)
    if r.status_code in (401, 403):
        raise IdentityError("refused", code)
    raise IdentityError(
        "unavailable", f"Supabase sign-in call answered {r.status_code} {code}".strip()
    )

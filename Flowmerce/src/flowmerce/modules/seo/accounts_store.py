"""Flowmerce's own sign-in tables (new-database-sql/flowmerce_auth.sql), reached only through here:
`flowmerce.auth` for sign-in (this file), and the same helpers for Settings → Team
(team_accounts.py), which also reads `store` and keeps `access_role`.

Owner, 12 Dec 2026: Flowmerce's logins live in its own locked table instead of Supabase's shared
sign-in store. Only Flowmerce's server may read or change that table, with the project's
full-access key (FLOWMERCE_SUPABASE_SECRET_KEY), so every call here carries that key and never a
person's token.

Each call has a 15-second limit (one shared client, below, which tests replace with a stand-in
through `set_transport`). A read that cannot connect, times out, or gets a 429 or 5xx answer is tried again
twice, after 0.5 s and 1 s. A change is sent once, because a repeat could add a person twice or
count a wrong password twice. The once-a-minute check behind every page (`person_for_recheck`) is
tried once, with a 5-second limit, so a Supabase outage cannot hold pages up. Anything else raises
`SignInTableError` (with the answer's status and Postgres code), which the caller shows as "not
answering, try again" or, on Team, as the matching message (accounts.py and team.py state their
error strategies).

The person making a change is sent as X-Flowmerce-Actor, so the database's own history names them.
"""

from __future__ import annotations

import threading
import time
from typing import Any

import httpx

from .config import config

# One read gives everything sign-in needs: the person, their workspace's stores, their named
# access role and the stores picked for them. Each link is named (`!constraint`): many tables point
# at both workspace and store, and PostgREST refuses an embedding it could read two ways.
PERSON = (
    "id,workspace_id,email,name,role,all_stores,access_role_id,password_hash,"
    "must_change_password,is_active,password_changed_at,failed_sign_ins,locked_until,created_at,"
    "workspace!auth_workspace_id_fkey(name,store!store_workspace_id_fkey(code)),"
    "access_role!auth_workspace_id_access_role_id_fkey(name,section_levels),"
    "auth_store!auth_store_auth_id_fkey(store!auth_store_store_id_fkey(code))"
)
RETRY_WAITS = (0.5, 1.0)
RECHECK_TIMEOUT_SECONDS = 5
RETRY_STATUSES = {429, 500, 502, 503, 504}


class SignInTableError(Exception):
    """Supabase did not answer, or answered in a way Flowmerce cannot use. `status` is the HTTP
    answer (0: none), `code` the Postgres or PostgREST code when there was one."""

    def __init__(self, message: str, status: int = 0, code: str = ""):
        super().__init__(message)
        self.status = status
        self.code = code


# ---------------- deleted people ----------------

# The address a deleted person's row is left with (team_accounts.remove_person): the table never
# drops a row. ".invalid" can never be a real address (RFC 2606).
DELETED_AT = "@deleted.invalid"


def deleted_address(auth_id: str) -> str:
    return f"deleted+{auth_id}{DELETED_AT}"


def is_deleted(row: dict[str, Any]) -> bool:
    return str(row.get("email") or "").endswith(DELETED_AT)


# ---------------- sign-in ----------------


def person_by_email(email: str) -> dict[str, Any] | None:
    """The person with this email (stored in lower case), switched off or not; None when there
    is none."""
    return _first(read_rows("auth", {"select": PERSON, "email": f"eq.{email}"}))


def person_by_id(auth_id: str) -> dict[str, Any] | None:
    """The person with this id; None when there is none."""
    return _first(read_rows("auth", {"select": PERSON, "id": f"eq.{auth_id}"}))


def person_for_recheck(auth_id: str) -> dict[str, Any] | None:
    """The person with this id, for a session's once-a-minute check: one try, 5-second limit."""
    params = {"select": PERSON, "id": f"eq.{auth_id}"}
    r = _try_once("GET", "auth", _headers(), params=params, timeout=RECHECK_TIMEOUT_SECONDS)
    if r is None:
        raise SignInTableError("Supabase did not answer the sign-in table within 5 seconds.")
    return _first(_rows(r, "auth"))


def active_owners() -> list[dict[str, Any]]:
    """Every switched-on owner, oldest first (the owner key's first sign-in, accounts.py)."""
    params = {"role": "eq.owner", "is_active": "is.true", "order": "created_at.asc,id.asc"}
    return read_rows("auth", {"select": PERSON, **params})


def save_sign_in(
    auth_id: str, changes: dict[str, Any], *, failures_were: int | None = None
) -> bool:
    """Write a sign-in's outcome (time, wrong-password count, pause). With `failures_were` the
    change is made only while the count still holds that value, so two wrong passwords at the
    same moment cannot both count from the same number. True when the row was changed."""
    where = {"id": f"eq.{auth_id}"}
    if failures_were is not None:
        where["failed_sign_ins"] = f"eq.{failures_were}"
    return bool(change_rows("PATCH", "auth", params=where, json=changes, actor=auth_id))


def save_password(
    auth_id: str, password_hash: str, changed_at: str, *, actor: str
) -> dict[str, Any]:
    """Store a person's new scrambled password, chosen by themselves, and return the row as it
    is now."""
    rows = change_rows(
        "PATCH",
        "auth",
        params={"select": PERSON, "id": f"eq.{auth_id}"},
        json={
            "password_hash": password_hash,
            "must_change_password": False,
            "password_changed_at": changed_at,
        },
        actor=actor,
    )
    if not rows:
        raise SignInTableError(
            f"Flowmerce sign-in {auth_id} was not found when saving the password."
        )
    return rows[0]


# ---------------- any of the sign-in tables ----------------


def read_rows(table: str, params: dict[str, str]) -> list[dict[str, Any]]:
    """The rows of a `flowmerce` table these filters pick; tried up to three times."""
    headers = _headers()
    for wait in (*RETRY_WAITS, None):
        r = _try_once("GET", table, headers, params=params)
        if r is not None and r.status_code not in RETRY_STATUSES:
            return _rows(r, table)
        if wait is None:
            break
        time.sleep(wait)
    raise SignInTableError(f"Supabase did not answer the {table} table after three tries.")


def change_rows(
    method: str,
    table: str,
    *,
    params: dict[str, str] | None = None,
    json: Any = None,
    actor: str,
) -> list[dict[str, Any]]:
    """Add (POST), change (PATCH) or remove (DELETE) rows, sent once, naming the person who does
    it. The rows as they are afterwards."""
    headers = _headers({"Prefer": "return=representation", "X-Flowmerce-Actor": actor})
    r = _try_once(method, table, headers, params=params or {}, json=json)
    if r is None:
        raise SignInTableError(f"Supabase did not answer a change to the {table} table.")
    return _rows(r, table)


# ---------------- HTTP ----------------

_http: httpx.Client | None = None
_http_lock = threading.Lock()


def set_transport(transport: httpx.BaseTransport | None) -> None:
    """Tests: answer the table calls from a stand-in. None goes back to the real network."""
    global _http
    with _http_lock:
        if _http is not None:
            _http.close()
        _http = httpx.Client(timeout=15, transport=transport) if transport is not None else None


def _client() -> httpx.Client:
    global _http
    with _http_lock:
        if _http is None:
            _http = httpx.Client(timeout=15)
        return _http


def _headers(extra: dict[str, str] | None = None) -> dict[str, str]:
    key = config.identity_secret_key
    sent = {
        "apikey": key,
        "Accept": "application/json",
        "Accept-Profile": config.identity_schema,
        "Content-Profile": config.identity_schema,
        **(extra or {}),
    }
    if key.startswith("eyJ"):  # an older service-role key is a token; sb_secret_ keys are not
        sent["Authorization"] = f"Bearer {key}"
    return sent


def _try_once(method: str, table: str, headers: dict[str, str], **kw: Any) -> httpx.Response | None:
    """One call; None when it could not connect or ran out of time."""
    try:
        url = f"{config.identity_url}/rest/v1/{table}"
        return _client().request(method, url, headers=headers, **kw)
    except httpx.HTTPError:
        return None


def _rows(r: httpx.Response, table: str) -> list[dict[str, Any]]:
    if r.status_code == 204:
        return []
    if r.status_code not in (200, 201):
        code = _code(r)
        raise SignInTableError(
            f"The {table} table answered {r.status_code} {code}".strip(), r.status_code, code
        )
    try:
        rows = r.json()
    except ValueError as e:
        raise SignInTableError(f"The {table} table sent an answer Flowmerce could not read.") from e
    if not isinstance(rows, list):
        raise SignInTableError(f"The {table} table sent an answer Flowmerce could not read.")
    return [x for x in rows if isinstance(x, dict)]


def _code(r: httpx.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return ""
    return str(body.get("code") or "") if isinstance(body, dict) else ""


def _first(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    if len(rows) > 1:  # the email and the id are unique in the table: more than one is a fault
        raise SignInTableError("The sign-in table sent more than one person for one email or id.")
    return rows[0] if rows else None

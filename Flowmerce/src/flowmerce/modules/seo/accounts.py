"""Sign-in against Flowmerce's own table, `flowmerce.auth` (owner, 12 Dec 2026; ADR 0014).

On when the hosted copy has FLOWMERCE_SIGN_IN=flowmerce together with FLOWMERCE_SUPABASE_URL and
the project's secret key (config.own_sign_in_on). Off, the sign-in before it (Supabase's shared
store, identity.py) is unchanged.

  * Flowmerce's server checks the password against the scrambled one in the table. An unknown
    email, or a person with no password yet, costs the same scrambling work as a wrong password.
    Known limit: a wrong password for a real account also saves its count (one more database
    write), so someone timing answers closely could tell an account exists; the pauses below
    limit how often they can try.
  * Eight wrong passwords in a row pause the account for 15 minutes. The count and the pause are
    kept in the table, so a restart does not clear them; auth.py's pauses per name and per
    address still apply on top.
  * A new person, or one whose password an owner or admin reset, must choose their own before
    anything else opens: the server refuses every other call until they do.
  * The owner key signs in only while no switched-on owner has a password, as the oldest such
    owner, who must then choose one. Once any owner has a password, it signs nobody in.
  * A session reads its person again at most once a minute (one try, 5 seconds). Switched off,
    gone, without access, or a password changed since the session began: the session ends.

Error strategy:
  * Loud, to the person: a wrong password (401), a paused account (429), no access (403), and
    Supabase not answering at sign-in or at a password change (503, "try again in a minute").
  * Quiet fallback, logged: FLOWMERCE_SIGN_IN set without the URL or secret key keeps today's
    sign-in (app.py says so at start). A session whose once-a-minute read cannot reach Supabase
    keeps its last known access for 15 minutes, then ends.
  * Log only: a wrong password whose count could not be saved; the answer is still "wrong
    password" and auth.py's pauses still count it.
Logs name a person by their sign-in id, never their email.
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from . import accounts_store, auth, identity, section_access
from .accounts_store import SignInTableError
from .config import own_sign_in_on
from .db import all_rows, get, now, run

log = logging.getLogger(__name__)

WRONG_PASSWORDS_BEFORE_PAUSE = 8
PAUSE = timedelta(minutes=15)
RECHECK_SECONDS = 60  # how often a session reads its person again
OUTAGE_GRACE_SECONDS = 15 * 60  # Supabase unreachable: keep the last known access this long
ROLE_LABELS = {"owner": "Owner", "admin": "Admin", "member": "Member"}
# What a person who must choose a new password may still call: who they are, the change, sign-out.
OPEN_BEFORE_NEW_PASSWORD = {"/api/auth/me", "/api/auth/password", "/api/auth/logout"}


class SignInRefusedError(Exception):
    """code: invalid (wrong email or password) | paused | no_access | owner_key_retired."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def enabled() -> bool:
    return own_sign_in_on()


def ensure_tables() -> None:
    """One row per Flowmerce session that began with this sign-in. Made here, outside the numbered
    migrations (as identity.py does), so it cannot clash with other branches' migration numbers;
    safe at every start."""
    run("""CREATE TABLE IF NOT EXISTS account_sessions (
             session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
             auth_id TEXT NOT NULL,
             password_changed_at TEXT,
             access_json TEXT NOT NULL,
             checked_at REAL NOT NULL,
             tried_at REAL NOT NULL DEFAULT 0)""")


# ---------------- signing in ----------------


def check_password(email: str, password: str, at: datetime) -> dict[str, Any]:
    """The person this email and password sign in as, with the sign-in saved.
    Raises SignInRefusedError."""
    person = accounts_store.person_by_email(email)
    if person is None:
        _spend_a_check(password)  # an unknown email takes as long as a wrong password
        raise SignInRefusedError("invalid")
    if is_paused(person, at):
        raise SignInRefusedError("paused")
    stored = person.get("password_hash")
    if not stored:
        _spend_a_check(password)  # no password yet: as long as a wrong one, never a match
    if not stored or not auth.verify_password(password, stored):
        count_wrong_password(person, at)
        raise SignInRefusedError("invalid")
    if access_of(person) is None:
        raise SignInRefusedError("no_access")
    signed_in = {"failed_sign_ins": 0, "locked_until": None, "last_sign_in_at": stamp(at)}
    accounts_store.save_sign_in(person["id"], signed_in)
    return person


def owner_for_owner_key() -> dict[str, Any]:
    """The owner the owner key signs in as: the oldest switched-on owner, while none of them has a
    password. Raises SignInRefusedError("owner_key_retired") once one has, or with no owner yet."""
    owners = accounts_store.active_owners()
    if not owners or any(o.get("password_hash") for o in owners):
        raise SignInRefusedError("owner_key_retired")
    return owners[0]


def is_paused(person: dict[str, Any], at: datetime) -> bool:
    """True while the pause after too many wrong passwords lasts; it ends exactly at
    `locked_until`."""
    until = moment(person.get("locked_until"))
    return until is not None and at < until


def after_wrong_password(failures: int, at: datetime) -> dict[str, Any]:
    """What one more wrong password changes: the count goes up, and the eighth in a row starts a
    pause (the count then starts again)."""
    if failures + 1 >= WRONG_PASSWORDS_BEFORE_PAUSE:
        return {"failed_sign_ins": 0, "locked_until": stamp(at + PAUSE)}
    return {"failed_sign_ins": failures + 1}


def count_wrong_password(person: dict[str, Any], at: datetime) -> None:
    """Save one more wrong password. When another one moved the count at the same moment, the
    count is read again and the change tried once more. A count that cannot be saved is logged:
    the person still gets "wrong password" and auth.py's pauses still count it."""
    try:
        if _count_from(person, at):
            return
        again = accounts_store.person_by_id(person["id"])
        counted = again is not None and _count_from(again, at)
    except SignInTableError as e:
        log.warning("Flowmerce sign-in %s: a wrong password was not counted (%s).", person["id"], e)
        return
    if not counted:
        log.warning("Flowmerce sign-in %s: a wrong password was not counted.", person["id"])


def _count_from(person: dict[str, Any], at: datetime) -> bool:
    failures = int(person.get("failed_sign_ins") or 0)
    changes = after_wrong_password(failures, at)
    return accounts_store.save_sign_in(person["id"], changes, failures_were=failures)


_dummy_hash = ""


def _spend_a_check(password: str) -> None:
    global _dummy_hash
    if not _dummy_hash:
        _dummy_hash = auth.hash_password(secrets.token_urlsafe(16))
    auth.verify_password(password, _dummy_hash)


# ---------------- what a person may open ----------------


def access_of(person: dict[str, Any]) -> dict[str, Any] | None:
    """What this person may open, in the shape the rest of Flowmerce reads (section_access.py).
    None when they may open nothing: switched off, a role this version does not know, or a member
    whose named access role opens no section (or who has none)."""
    role = str(person.get("role") or "")
    if not person.get("is_active") or role not in ROLE_LABELS:
        return None
    named = person.get("access_role") if isinstance(person.get("access_role"), dict) else {}
    levels = section_access.levels_from_access_row(
        {"section_levels": named.get("section_levels") or {}}, role
    )
    sections = section_access.open_sections(levels)
    if not sections:
        return None
    workspace = person.get("workspace") if isinstance(person.get("workspace"), dict) else {}
    has_password = bool(person.get("password_hash"))
    return {
        "db_role": role,
        "auth_id": str(person.get("id") or ""),
        "role": section_access.flowmerce_role(role, levels),
        "workspace_id": str(person.get("workspace_id") or ""),
        "workspace": str(workspace.get("name") or ""),
        "levels": levels,
        "sections": sections,
        "access_role": str(named.get("name") or "") or None,
        "stores": stores_of(person),
        "can_see_costs": role in ("owner", "admin"),
        "must_change_password": bool(person.get("must_change_password")) or not has_password,
        "has_password": has_password,
    }


def stores_of(person: dict[str, Any]) -> list[str]:
    """The store codes this person sees: every store of the workspace, or only those picked for
    them."""
    if person.get("all_stores"):
        workspace = person.get("workspace") if isinstance(person.get("workspace"), dict) else {}
        picked = workspace.get("store") or []
    else:
        picked = [x.get("store") for x in person.get("auth_store") or [] if isinstance(x, dict)]
    return sorted({str(s["code"]) for s in picked if isinstance(s, dict) and s.get("code")})


def refusal_before_new_password(user: dict[str, Any], path: str) -> str | None:
    """Why this call waits until the person has chosen their own password, or None when it may
    go ahead."""
    access = user.get("access") or {}
    if access.get("must_change_password") and path not in OPEN_BEFORE_NEW_PASSWORD:
        return "Choose your own password first."
    return None


# ---------------- sessions ----------------


def start_session(session_id: str, person: dict[str, Any], access: dict[str, Any]) -> None:
    run(
        "INSERT INTO account_sessions"
        " (session_id, auth_id, password_changed_at, access_json, checked_at, tried_at)"
        " VALUES (?,?,?,?,?,0)",
        session_id,
        person["id"],
        person.get("password_changed_at"),
        json.dumps(access),
        time.time(),
    )


_ROW = """SELECT u.id, u.email, u.name,
                 a.auth_id, a.password_changed_at, a.access_json, a.checked_at, a.tried_at
          FROM sessions s JOIN users u ON u.id = s.user_id
          JOIN account_sessions a ON a.session_id = s.id
          WHERE s.id = ? AND s.expires_at > ? AND u.active = 1"""
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()


def load_person(session_id: str) -> dict[str, Any] | None:
    """Who this session acts as, with their current access; None when the session is over."""
    row = get(_ROW, session_id, now())
    if not row:
        return None
    if not is_due(row, time.time()):
        return person_view(row, json.loads(row["access_json"]))
    with _lock_for(session_id):  # one read at a time per session
        row = get(_ROW, session_id, now())
        if not row:
            return None
        if not is_due(row, time.time()):
            return person_view(row, json.loads(row["access_json"]))
        return _read_again(session_id, row)


def is_due(row: dict[str, Any], t: float) -> bool:
    """True when a session should read its person again: a minute after the last read that worked
    and a minute after the last try, so a Supabase outage is tried once a minute, not on every
    page."""
    return t - max(row["checked_at"], row["tried_at"] or 0) >= RECHECK_SECONDS


def _read_again(session_id: str, row: dict[str, Any]) -> dict[str, Any] | None:
    try:
        person = accounts_store.person_for_recheck(row["auth_id"])
    except SignInTableError as e:
        return _last_known(session_id, row, e)
    access = access_of(person) if person else None
    if person is None or access is None:
        end(session_id)
        run("UPDATE users SET active = 0 WHERE id = ?", row["id"])
        return None
    if person.get("password_changed_at") != row["password_changed_at"]:
        end(session_id)  # the password changed: a reset, or on another device
        return None
    run(
        "UPDATE account_sessions SET access_json = ?, checked_at = ? WHERE session_id = ?",
        json.dumps(access),
        time.time(),
        session_id,
    )
    return person_view(row, access)


def _last_known(session_id: str, row: dict[str, Any], e: Exception) -> dict[str, Any] | None:
    """Supabase did not answer: the last known access for 15 minutes, then the session ends."""
    if time.time() - row["checked_at"] < OUTAGE_GRACE_SECONDS:
        log.warning("Flowmerce sign-in %s: kept the last known access (%s).", row["auth_id"], e)
        run(
            "UPDATE account_sessions SET tried_at = ? WHERE session_id = ?", time.time(), session_id
        )
        return person_view(row, json.loads(row["access_json"]))
    log.warning(
        "Flowmerce sign-in %s: signed out, no answer for 15 minutes (%s).", row["auth_id"], e
    )
    end(session_id)
    return None


def person_view(row: dict[str, Any], access: dict[str, Any]) -> dict[str, Any]:
    """The signed-in person as every route sees them (request.state.user)."""
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "role": access["role"],
        "role_label": ROLE_LABELS[access["db_role"]],
        "access": access,
    }


def change_password(session_id: str, current: str, new: str, at: datetime) -> None:
    """The signed-in person chooses their own password. The current one is needed whenever they
    have one (only the owner key's first sign-in has none). This session stays signed in and
    starts from the new password. Raises SignInRefusedError ("invalid" for a wrong current
    password, "no_access") or SignInTableError when Supabase does not answer."""
    auth_id = get("SELECT auth_id FROM account_sessions WHERE session_id = ?", session_id)
    person = accounts_store.person_by_id(auth_id["auth_id"]) if auth_id else None
    if person is None or access_of(person) is None:
        raise SignInRefusedError("no_access")
    stored = person.get("password_hash")
    if stored and not auth.verify_password(current, stored):
        raise SignInRefusedError("invalid")
    saved = accounts_store.save_password(
        person["id"], auth.hash_password(new), stamp(at), actor=person["id"]
    )
    run(
        "UPDATE account_sessions SET password_changed_at = ?, access_json = ?, checked_at = ?"
        " WHERE session_id = ?",
        saved.get("password_changed_at"),
        json.dumps(access_of(saved) or access_of(person)),
        time.time(),
        session_id,
    )


def mirror(person: dict[str, Any], access: dict[str, Any]) -> dict[str, Any]:
    """The local record articles, tasks and the audit log point at for this person."""
    name = str(person.get("name") or person["email"].split("@")[0])
    return identity.mirror_user(person["email"], name, access)


def recheck_soon(auth_id: str) -> None:
    """Read this person again at their next click, so a change on Settings → Team applies at once
    instead of within the minute."""
    run("UPDATE account_sessions SET checked_at = 0, tried_at = 0 WHERE auth_id = ?", auth_id)


def end_all_for(auth_id: str) -> None:
    """Sign this person out of Flowmerce everywhere (switched off, or a password reset)."""
    for row in all_rows("SELECT session_id FROM account_sessions WHERE auth_id = ?", auth_id):
        end(row["session_id"])


def end(session_id: str) -> None:
    """End one session; its account_sessions row goes with it (ON DELETE CASCADE)."""
    run("DELETE FROM sessions WHERE id = ?", session_id)
    with _locks_guard:
        _locks.pop(session_id, None)


def _lock_for(session_id: str) -> threading.Lock:
    with _locks_guard:
        if len(_locks) > 2000:
            _locks.clear()
        return _locks.setdefault(session_id, threading.Lock())


# ---------------- time ----------------


def stamp(at: datetime) -> str:
    """A moment as the table stores it: UTC, ISO 8601."""
    return at.astimezone(UTC).isoformat()


def moment(value: object) -> datetime | None:
    """A stored moment read back; None when empty or unreadable."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None

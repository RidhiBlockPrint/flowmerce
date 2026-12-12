"""A stand-in for the ERP Supabase project, for the hosted-mode tests: sign-in (identity.py) and
Settings → Team (team.py). Loaded as a pytest plugin from tests/conftest.py. No test reaches the
network.

`FakeSupabase` is an httpx transport that behaves like the real project did when it was probed
(2026-11-25 for sign-in, 2026-12-11 for the team tables): Supabase Auth's token, user and logout
endpoints; its admin endpoints, answered only with the secret key; and the `flowmerce` REST tables
`my_access`, `member`, `access_role`, `store` and `member_store`, where only an active owner or
admin may change anything (a refused change touches no row, as row-level security does).
"""

import json
import re

import httpx
import pytest
from tests.fixtures.seo import PASSWORD, local_client

from flowmerce.modules.seo import auth, identity
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, get, run

H = {"X-Requested-With": "blog-ops"}
INTERNAL = "internal-secret-for-tests-0123456789"
FRONTEND = {**H, "X-Flowmerce-Internal": INTERNAL}
KEY = "sb_publishable_test_key"
SECRET = "sb_secret_test_key"
WS = "d4073f80-0000-0000-0000-000000000001"
STORES = {"RBP": "Ridhi Block Print", "CPC": "Cotton Print Club"}
ADMIN_USERS = re.compile(r"^/auth/v1/admin/users(?:/(?P<id>[^/]+))?$")


class FakeSupabase(httpx.BaseTransport):
    """Just enough of Supabase Auth and the `flowmerce` REST tables for these tests."""

    def __init__(self):
        self.people = {}  # email -> {id, password, name, role, active, stores, sections, ...}
        self.roles = {}  # id -> access_role row
        self.access_tokens = {}  # token -> email
        self.refresh_tokens = {}  # token -> email
        self.calls = []
        self.down = False
        self.broken = set()  # (method, table) answered 500, e.g. ("POST", "member")
        self.n = 0
        self.expires_in = 3600
        self.reject_password = None
        self.token_expired = False  # every table read or change answers 401 PGRST301
        self.refuse_changes = False  # the database's rules refuse every change, as for a non-admin

    # ---------------- test set-up ----------------

    def person(
        self,
        email,
        role="editor",
        *,
        password=PASSWORD,
        active=True,
        stores=("RBP", "CPC"),
        sections=("home", "shipping", "seo", "cro", "ads"),
        costs=False,
        member=True,
        name=None,
        levels=None,
        access_role=None,
        access_role_id=None,
        made_here=False,
    ):
        """`levels`: my_access.section_levels as the database works it out (access_roles.sql); None
        sends the view as it was before that file. `access_role_id`: a role made with `role()`."""
        self.people[email] = {
            "id": f"00000000-0000-4000-8000-{len(self.people):012d}",
            "email": email,
            "password": password,
            "name": name or email.split("@")[0].title(),
            "role": role,
            "active": active,
            "all_stores": set(stores) == set(STORES),
            "stores": list(stores),
            "sections": list(sections),
            "costs": costs,
            "member": member,
            "levels": levels,
            "access_role": access_role,
            "access_role_id": access_role_id,
            "app_metadata": {
                "provider": "email",
                **({"made_by": "flowmerce"} if made_here else {}),
            },
        }
        return self.people[email]

    def role(self, name, levels):
        rid = f"role-{len(self.roles) + 1}"
        self.roles[rid] = {
            "id": rid,
            "workspace_id": WS,
            "name": name,
            "section_levels": dict(levels),
        }
        return rid

    def by_id(self, user_id):
        return next((p for p in self.people.values() if p["id"] == user_id), None)

    def count(self, path):
        return sum(1 for _m, p, _q in self.calls if p == path)

    # ---------------- answering ----------------

    def handle_request(self, request):
        path, params = request.url.path, dict(request.url.params)
        self.calls.append((request.method, path, params))
        if self.down:
            raise httpx.ConnectError("Supabase is down", request=request)
        body = json.loads(request.content) if request.content else {}
        admin = ADMIN_USERS.match(path)
        if admin:
            if request.headers.get("apikey") != SECRET:
                return httpx.Response(401, json={"message": "Invalid API key"})
            if (request.method, "admin/users") in self.broken:
                return httpx.Response(500, json={"message": "broken for the test"})
            return self._admin_users(request.method, admin.group("id"), body)
        if request.headers.get("apikey") != KEY:
            return httpx.Response(401, json={"message": "Invalid API key"})
        bearer = request.headers.get("authorization", "").removeprefix("Bearer ")
        who = self.access_tokens.get(bearer)
        if path.startswith("/auth/v1/"):
            return self._auth(request.method, path, params, body, bearer, who)
        if path.startswith("/rest/v1/"):
            if request.headers.get("accept-profile") != "flowmerce":
                return httpx.Response(406, json={"message": "wrong schema"})
            if not who:  # the publishable key alone opens nothing
                return httpx.Response(
                    401, json={"code": "42501", "message": "permission denied for schema flowmerce"}
                )
            if self.token_expired:
                return httpx.Response(401, json={"code": "PGRST301", "message": "JWT expired"})
            table = path.removeprefix("/rest/v1/")
            if (request.method, table) in self.broken:
                return httpx.Response(500, json={"message": "broken for the test"})
            return self._rest(request.method, table, params, body, self.people[who])
        return httpx.Response(404, json={"message": "not found"})

    def _issue(self, email):
        self.n += 1
        access, refresh = f"access-{self.n}", f"refresh-{self.n}"
        self.access_tokens[access] = email
        self.refresh_tokens[refresh] = email
        return httpx.Response(
            200,
            json={
                "access_token": access,
                "refresh_token": refresh,
                "token_type": "bearer",
                "expires_in": self.expires_in,
                "user": {"id": self.people[email]["id"], "email": email},
            },
        )

    def _auth(self, method, path, params, body, bearer, who):
        if path == "/auth/v1/token" and params.get("grant_type") == "password":
            p = self.people.get(str(body.get("email", "")).lower())
            if not p or p["password"] != body.get("password"):
                return httpx.Response(
                    400,
                    json={
                        "code": 400,
                        "error_code": "invalid_credentials",
                        "msg": "Invalid login credentials",
                    },
                )
            return self._issue(str(body["email"]).lower())
        if path == "/auth/v1/token" and params.get("grant_type") == "refresh_token":
            email = self.refresh_tokens.pop(
                body.get("refresh_token"), None
            )  # single use, like Supabase
            if not email:
                return httpx.Response(
                    400,
                    json={
                        "code": 400,
                        "error_code": "refresh_token_not_found",
                        "msg": "Invalid Refresh Token",
                    },
                )
            return self._issue(email)
        if path == "/auth/v1/logout":
            if who:
                del self.access_tokens[bearer]
                for t in [
                    t
                    for t, e in self.refresh_tokens.items()
                    if e == who and t.split("-")[1] == bearer.split("-")[1]
                ]:
                    del self.refresh_tokens[t]
            return httpx.Response(204)
        if path == "/auth/v1/user" and method == "PUT":
            if not who:
                return httpx.Response(401, json={"error_code": "bad_jwt"})
            if self.reject_password:
                return httpx.Response(
                    422, json={"code": 422, "error_code": self.reject_password, "msg": "no"}
                )
            self.people[who]["password"] = body["password"]
            return httpx.Response(200, json={"id": self.people[who]["id"]})
        return httpx.Response(404, json={"message": "not found"})

    def _admin_users(self, method, user_id, body):
        if method == "POST" and user_id is None:
            email = str(body.get("email", "")).lower()
            if email in self.people:
                return httpx.Response(
                    422,
                    json={"code": 422, "error_code": "email_exists", "msg": "already registered"},
                )
            if self.reject_password:
                return httpx.Response(
                    422, json={"code": 422, "error_code": self.reject_password, "msg": "no"}
                )
            p = self.person(email, "viewer", password=body["password"], member=False, sections=())
            p["app_metadata"] = {"provider": "email", **(body.get("app_metadata") or {})}
            return httpx.Response(
                200, json={"id": p["id"], "email": email, "app_metadata": p["app_metadata"]}
            )
        p = self.by_id(user_id)
        if p is None:
            return httpx.Response(
                404, json={"code": 404, "error_code": "user_not_found", "msg": "User not found"}
            )
        if method == "PUT":
            p["password"] = body["password"]
        if (
            method == "DELETE"
        ):  # member and member_store go too: ON DELETE CASCADE, as on the ERP project
            del self.people[p["email"]]
        return httpx.Response(
            200, json={"id": p["id"], "email": p["email"], "app_metadata": p["app_metadata"]}
        )

    def _rest(self, method, table, params, body, me):
        visible = me["member"] and me["active"]
        may_change = visible and me["role"] in ("owner", "admin") and not self.refuse_changes
        if method != "GET" and not may_change:
            return httpx.Response(
                200 if method != "POST" else 403, json=[] if method != "POST" else {"code": "42501"}
            )
        if table == "my_access":
            return httpx.Response(200, json=self._my_access(me) if visible else [])
        handler = getattr(self, f"_{table}", None)
        if handler is None or not visible:
            return httpx.Response(200 if handler else 404, json=[])
        return handler(method, params, body)

    def _my_access(self, p):
        role = self.roles.get(p["access_role_id"]) if p["access_role_id"] else None
        named = (
            {
                "access_role_id": role["id"],
                "access_role_name": role["name"],
                "section_levels": role["section_levels"],
            }
            if role
            else {
                "access_role_id": "role-x",
                "access_role_name": p["access_role"],
                "section_levels": p["levels"],
            }
            if p["levels"] is not None
            else {}
        )
        codes = list(STORES) if p["all_stores"] else p["stores"]
        return [
            {
                "workspace_id": WS,
                "workspace_name": "Ridhi",
                "role": p["role"],
                "title": None,
                "can_see_costs": p["costs"],
                "sections": p["sections"],
                "store_id": f"store-{code}",
                "store": code,
                "store_name": STORES[code],
                **named,
            }
            for code in codes
        ]

    def _member(self, method, params, body):
        members = [p for p in self.people.values() if p["member"]]
        if method == "POST":
            p = self.by_id(body["user_id"])
            p.update(
                member=True,
                name=body["display_name"],
                role=body["role"],
                active=body["is_active"],
                all_stores=body["all_stores"],
                access_role_id=body.get("access_role_id"),
                sections=list(body.get("sections") or []),
                stores=[],
            )
            return httpx.Response(201, json=[self._member_row(p)])
        chosen = [p for p in members if _matches(self._member_row(p), params)]
        if method == "DELETE":
            for p in chosen:
                p.update(member=False, stores=[])
            return httpx.Response(200, json=[])
        if method == "PATCH":
            names = {"display_name": "name", "is_active": "active"}
            for p in chosen:
                p.update({names.get(k, k): v for k, v in body.items()})
        return httpx.Response(200, json=[self._member_row(p) for p in chosen])

    def _member_row(self, p):
        return {
            "workspace_id": WS,
            "user_id": p["id"],
            "display_name": p["name"],
            "role": p["role"],
            "is_active": p["active"],
            "all_stores": p["all_stores"],
            "sections": p["sections"],
            "can_see_costs": p["costs"],
            "access_role_id": p["access_role_id"],
        }

    def _access_role(self, method, params, body):
        chosen = [r for r in self.roles.values() if _matches(r, params)]
        taken = {r["name"].strip().lower(): r["id"] for r in self.roles.values()}
        if method in ("POST", "PATCH") and "name" in body:
            owner = taken.get(body["name"].strip().lower())
            if owner and (method == "POST" or [r["id"] for r in chosen] != [owner]):
                return httpx.Response(409, json={"code": "23505", "message": "duplicate key"})
        if method == "POST":
            rid = self.role(body["name"], body["section_levels"])
            return httpx.Response(201, json=[self.roles[rid]])
        if method == "PATCH":
            for r in chosen:
                r.update(body)
        if method == "DELETE":
            if any(p["access_role_id"] in [r["id"] for r in chosen] for p in self.people.values()):
                return httpx.Response(409, json={"code": "23503", "message": "still referenced"})
            for r in chosen:
                del self.roles[r["id"]]
        return httpx.Response(200, json=chosen)

    def _store(self, method, params, body):
        return httpx.Response(
            200,
            json=[
                {"workspace_id": WS, "id": f"store-{c}", "code": c, "name": n}
                for c, n in sorted(STORES.items())
            ],
        )

    def _member_store(self, method, params, body):
        if method == "POST":
            for row in body:
                self.by_id(row["user_id"])["stores"].append(row["store_id"].removeprefix("store-"))
            return httpx.Response(201, json=body)
        if method == "DELETE":
            p = self.by_id(params["user_id"].removeprefix("eq."))
            p["stores"] = []
            return httpx.Response(200, json=[])
        rows = [
            {"workspace_id": WS, "user_id": p["id"], "store_id": f"store-{c}"}
            for p in self.people.values()
            if p["member"] and not p["all_stores"]
            for c in p["stores"]
        ]
        return httpx.Response(200, json=rows)


def _matches(row, params):
    """PostgREST's `column=eq.value` filters (the only kind these tests send)."""
    filters = {k: v.removeprefix("eq.") for k, v in params.items() if v.startswith("eq.")}
    return all(str(row.get(k)) == v for k, v in filters.items())


@pytest.fixture
def supabase(monkeypatch, users):
    """Hosted mode with Supabase sign-in, answered by a FakeSupabase. Local records made during
    the test are removed."""
    fake = FakeSupabase()
    monkeypatch.setattr(config, "hosted", True)
    monkeypatch.setattr(config, "internal_secret", INTERNAL)
    monkeypatch.setattr(config, "login_user", "admin")
    monkeypatch.setattr(config, "login_password", "owner-key-for-tests-0123456789")
    monkeypatch.setattr(config, "identity_url", "https://project.supabase.test")
    monkeypatch.setattr(config, "identity_key", KEY)
    monkeypatch.setattr(config, "identity_secret_key", SECRET)
    identity.set_transport(fake)
    identity.ensure_tables()
    auth._failures.clear()
    before = {r["id"]: r for r in all_rows("SELECT * FROM users")}
    audit_from = get("SELECT COALESCE(MAX(id), 0) n FROM audit_log")["n"]
    yield fake
    identity.set_transport(None)
    auth._failures.clear()
    run("DELETE FROM sessions")
    run("DELETE FROM audit_log WHERE id > ?", audit_from)
    for row in all_rows("SELECT id FROM users"):
        if row["id"] not in before:
            run("DELETE FROM users WHERE id = ?", row["id"])
    for uid, r in before.items():
        run(
            "UPDATE users SET email = ?, name = ?, role = ?, password_hash = ?, active = ?,"
            " last_login_at = ? WHERE id = ?",
            r["email"],
            r["name"],
            r["role"],
            r["password_hash"],
            r["active"],
            r["last_login_at"],
            uid,
        )


def login(app, email, password=PASSWORD, **extra):
    return local_client(app).post(
        "/api/auth/login",
        headers=FRONTEND,
        json={"username": email, "password": password, "address": "203.0.113.7", **extra},
    )


def signed_in(app, email, password=PASSWORD):
    r = login(app, email, password)
    assert r.status_code == 200, r.text
    c = local_client(app)
    c.cookies.set(
        "fm_session", f"v2.4102444800.{r.json()['token']}.signature-checked-by-the-frontend"
    )
    return c


def age_checks(seconds=identity.RECHECK_SECONDS + 1):
    """As if this much time had passed since each session's access was last read."""
    run("UPDATE identity_sessions SET checked_at = checked_at - ?", seconds)

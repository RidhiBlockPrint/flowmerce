"""A stand-in for Flowmerce's own sign-in table, `flowmerce.auth`
(new-database-sql/flowmerce_auth.sql), for the tests of accounts.py. Loaded as a pytest plugin from
tests/conftest.py. No test reaches the network.

`FakeAuthTable` is an httpx transport answering PostgREST for the sign-in tables as they behave:
only the secret key opens them, the `flowmerce` schema must be named, `eq.`/`is.` filters, and a
PATCH or DELETE touches only the rows its filters match (so a count read twice at once moves once).
`auth` rows are sent with their workspace, stores and named access role, as accounts_store.PERSON
asks. For Settings → Team it also keeps `access_role`, `store` and `auth_store`, refuses a second
person with the same email or a second role with the same name (23505), and a role still given to
someone (23503), as the table's own keys do.
"""

import json

import httpx
import pytest
from tests.fixtures.seo import PASSWORD, local_client

from flowmerce.modules.seo import accounts, auth, identity
from flowmerce.modules.seo.config import config
from flowmerce.modules.seo.db import all_rows, get, run

H = {"X-Requested-With": "blog-ops"}
INTERNAL = "internal-secret-for-tests-0123456789"
FRONTEND = {**H, "X-Flowmerce-Internal": INTERNAL}
SECRET = "sb_secret_test_key"
OWNER_KEY = ("admin", "owner-key-for-tests-0123456789")
WORKSPACE = {"name": "Ridhi Home", "store": [{"code": "RBP"}, {"code": "CPC"}]}


class FakeAuthTable(httpx.BaseTransport):
    """Just enough of PostgREST over flowmerce.auth for these tests."""

    def __init__(self):
        self.rows = {}  # id -> row as stored
        self.roles = {}  # access role id -> {name, section_levels}
        self.stores = {"store-rbp": "RBP", "store-cpc": "CPC"}  # store id -> code
        self.calls = []  # (method, params, actor, table)
        self.down = False
        self.failures_left = 0  # answer this many calls with 503 before answering properly
        self.refuse_writes = False  # every change answers 400, as a column the table lacks would

    # ---------------- test set-up ----------------

    def person(
        self,
        email,
        role="member",
        *,
        password=PASSWORD,
        active=True,
        must_change=False,
        access_role=None,
        all_stores=True,
        stores=(),
        failed=0,
        locked_until=None,
    ):
        """`password` None: the person has none yet. `access_role`: an id from `role()`."""
        n = len(self.rows)
        row = {
            "id": f"00000000-0000-4000-9000-{n:012d}",
            "workspace_id": "ws-1",
            "email": email,
            "name": email.split("@")[0].title(),
            "role": role,
            "all_stores": all_stores,
            "password_hash": auth.hash_password(password) if password else None,
            "must_change_password": must_change,
            "is_active": active,
            "password_changed_at": "2026-12-01T00:00:00+00:00" if password else None,
            "failed_sign_ins": failed,
            "locked_until": locked_until,
            "created_at": f"2026-12-01T00:00:{n:02d}+00:00",
            "last_sign_in_at": None,
            "access_role_id": access_role,
            "stores": list(stores),
        }
        self.rows[row["id"]] = row
        return row

    def role(self, name, levels, workspace="ws-1"):
        rid = f"role-{len(self.roles) + 1}"
        self.roles[rid] = {"name": name, "section_levels": dict(levels), "workspace_id": workspace}
        return rid

    def by_email(self, email):
        return next(r for r in self.rows.values() if r["email"] == email)

    # ---------------- answering ----------------

    def handle_request(self, request):
        params = dict(request.url.params)
        table = request.url.path.removeprefix("/rest/v1/")
        actor = request.headers.get("x-flowmerce-actor")
        self.calls.append((request.method, params, actor, table))
        if self.down:
            raise httpx.ConnectError("Supabase is down", request=request)
        if self.failures_left:
            self.failures_left -= 1
            return httpx.Response(503, json={"message": "busy"})
        if table not in ("auth", "access_role", "store", "auth_store"):
            return httpx.Response(404, json={"message": "not found"})
        # The table gives the public key and signed-in people nothing.
        if request.headers.get("apikey") != SECRET:
            return httpx.Response(
                401, json={"code": "42501", "message": "permission denied for table auth"}
            )
        if request.headers.get("accept-profile") != "flowmerce":
            return httpx.Response(406, json={"message": "wrong schema"})
        if request.method != "GET" and self.refuse_writes:
            return httpx.Response(400, json={"code": "PGRST204", "message": "refused for the test"})
        body = json.loads(request.content) if request.content else None
        if table != "auth":
            return getattr(self, f"_{table}")(request.method, params, body)
        if request.method == "POST":
            return self._add_person(body)
        found = sorted(
            (r for r in self.rows.values() if _matches(r, params)),
            key=lambda r: (r["created_at"], r["id"]),
        )
        if request.method == "PATCH":
            for row in found:
                row.update(json.loads(request.content))
        return httpx.Response(200, json=[self._sent(r) for r in found])

    def _add_person(self, body):
        if any(r["email"] == body["email"] for r in self.rows.values()):
            return _key_taken("auth_email_key")
        n = len(self.rows)
        row = {
            "id": f"00000000-0000-4000-9000-{n:012d}",
            "all_stores": True,
            "access_role_id": None,
            "password_changed_at": None,
            "failed_sign_ins": 0,
            "locked_until": None,
            "created_at": f"2026-12-01T00:00:{n:02d}+00:00",
            "last_sign_in_at": None,
            "stores": [],
            **body,
        }
        self.rows[row["id"]] = row
        return httpx.Response(201, json=[self._sent(row)])

    def _access_role(self, method, params, body):
        found = [
            rid
            for rid, r in self.roles.items()
            if _matches({"id": rid, **r}, params)
        ]
        if method == "POST":
            if any(r["name"] == body["name"] for r in self.roles.values()):
                return _key_taken("access_role_workspace_id_name_key")
            found = [self.role(body["name"], body["section_levels"])]
        if method == "PATCH":
            if "name" in body and any(
                r["name"] == body["name"] and rid not in found for rid, r in self.roles.items()
            ):
                return _key_taken("access_role_workspace_id_name_key")
            for rid in found:
                self.roles[rid].update(body)
        sent = [{"id": rid, **self.roles[rid]} for rid in found]
        if method == "DELETE":
            if any(r["access_role_id"] in found for r in self.rows.values()):
                return httpx.Response(409, json={"code": "23503", "message": "still referred to"})
            for rid in found:
                del self.roles[rid]
        return httpx.Response(200, json=sent)

    def _store(self, method, params, body):
        return httpx.Response(
            200,
            json=[
                {"id": sid, "workspace_id": "ws-1", "code": code, "name": f"{code} store"}
                for sid, code in self.stores.items()
            ],
        )

    def _auth_store(self, method, params, body):
        ids = {code: sid for sid, code in self.stores.items()}
        if method == "POST":
            for link in body:
                self.rows[link["auth_id"]]["stores"].append(self.stores[link["store_id"]])
            return httpx.Response(201, json=body)
        links = [
            {"auth_id": r["id"], "store_id": ids[code]}
            for r in self.rows.values()
            for code in r["stores"]
            if _matches({"auth_id": r["id"]}, params)
        ]
        if method == "DELETE":
            for r in self.rows.values():
                if _matches({"auth_id": r["id"]}, params):
                    r["stores"] = []
        return httpx.Response(200, json=links)

    def _sent(self, row):
        named = self.roles.get(row["access_role_id"])
        return {
            **{k: v for k, v in row.items() if k != "stores"},
            "workspace": WORKSPACE,
            "access_role": named,
            "auth_store": [{"store": {"code": c}} for c in row["stores"]],
        }


def _key_taken(constraint):
    return httpx.Response(
        409, json={"code": "23505", "message": f"duplicate key value violates {constraint}"}
    )


def _matches(row, params):
    for column, test in params.items():
        if column in ("select", "order"):
            continue
        op, _, value = test.partition(".")
        if op == "eq" and str(row.get(column)) != value:
            return False
        if (
            op == "is"
            and row.get(column) is not {"true": True, "false": False, "null": None}[value]
        ):
            return False
    return True


@pytest.fixture
def own_sign_in(monkeypatch, users):
    """Hosted mode with Flowmerce's own sign-in, answered by a FakeAuthTable. Local records made
    in the test are
    removed afterwards."""
    fake = FakeAuthTable()
    monkeypatch.setattr(config, "hosted", True)
    monkeypatch.setattr(config, "internal_secret", INTERNAL)
    monkeypatch.setattr(config, "login_user", OWNER_KEY[0])
    monkeypatch.setattr(config, "login_password", OWNER_KEY[1])
    monkeypatch.setattr(config, "identity_url", "https://project.supabase.test")
    monkeypatch.setattr(config, "identity_key", "sb_publishable_test_key")
    monkeypatch.setattr(config, "identity_secret_key", SECRET)
    monkeypatch.setattr(config, "own_sign_in", True)
    monkeypatch.setattr("flowmerce.modules.seo.accounts_store.RETRY_WAITS", (0, 0))
    identity.set_transport(fake)
    accounts.ensure_tables()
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


def login(app, email, password=PASSWORD):
    return local_client(app).post(
        "/api/auth/login",
        headers=FRONTEND,
        json={"username": email, "password": password, "address": "203.0.113.7"},
    )


def signed_in(app, email, password=PASSWORD):
    r = login(app, email, password)
    assert r.status_code == 200, r.text
    c = local_client(app)
    c.cookies.set(
        "fm_session", f"v2.4102444800.{r.json()['token']}.signature-checked-by-the-frontend"
    )
    return c


def age_checks(seconds=accounts.RECHECK_SECONDS + 1):
    """As if this much time had passed since each session last read its person."""
    run(
        "UPDATE account_sessions SET checked_at = checked_at - ?, tried_at = tried_at - ?",
        seconds,
        seconds,
    )

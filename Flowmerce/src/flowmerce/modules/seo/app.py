"""FastAPI application: the local-only guard, security headers, the local operator identity, the CSRF
guard and the /api router. This is the backend API only; the Next.js frontend (frontend/) renders the pages
and forwards /api/* here.

Every request is refused with 403 unless it comes from a loopback address. The single exception is POST /api/hooks/workflow, which has its
own X-Workflow-Secret check.

Local operator mode (your own computer): requests that pass act as the local administrator record; there is no sign-in.
Hosted mode (config.hosted): the loopback caller is the Next.js frontend, and each /api call acts as the person whose
session cookie it carries (401 without one). Only the frontend's own sign-in call, POST /api/auth/login, runs without a session."""
from __future__ import annotations

import secrets
import traceback

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from . import identity
from .api import api
from .audit import audit
from .auth import (
    LOCAL_OPERATOR_PASSWORD_HASH,
    is_internal_call,
    is_loopback_client,
    load_user,
    local_operator,
)
from .bundles import bundles
from .config import config
from .db import get, now, open_db, run
from .integrations.status import sweep_stuck_syncs
from .services import ai_jobs
from .services.runs import sweep_interrupted_runs
from .services.scheduler import start_scheduler
from .util import HttpError

# The backend only returns JSON (and the /api/docs page, which is exempt below), so nothing may load or embed.
CSP = "default-src 'none'; frame-ancestors 'none'"

# API paths -> the section a person needs for them in Supabase (flowmerce.member.sections).
# Supabase has no Creative section; Creative Strategist works on the ads, so it goes with Ads
# (frontend lib/routes.mjs does the same).
SECTION_PATHS = {
    "/api/shipping": "shipping",
    "/api/cro": "cro",
    "/api/ads": "ads",
    "/api/creative": "ads",
}


def access_refusal(user: dict, method: str, path: str) -> str | None:
    """Why this person's access (from Supabase, identity.py) rules the call out, or None.

    Checked before any handler, on top of the per-route permission checks:
      * a viewer changes nothing, anywhere (Shipping and CRO routes only ask for "view");
      * Shipping, CRO, Ads and Creative are closed to people who were not given that section
        (Home's combined read leaves out the Shipping summary for them, bundles.py).
    SEO & Blog routes are not matched to a section here; the menu hides them. A person without Supabase access
    (local operator mode, or the earlier local accounts) is not affected."""
    access = user.get("access")
    if not access:
        return None
    for prefix, section in SECTION_PATHS.items():
        if (path == prefix or path.startswith(prefix + "/")) and section not in access["sections"]:
            return f"You have not been given the {section.upper() if section == 'cro' else section.capitalize()} section."
    if access["supabase_role"] == "viewer" and method not in ("GET", "HEAD", "OPTIONS") and not path.startswith("/api/auth/"):
        return "Your role can look at everything but cannot change anything."
    return None


def create_app() -> FastAPI:
    app = FastAPI(title="Blog Ops", docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        # The workflow webhook is the only thing reachable from other computers: it checks its own secret.
        # The match is exact (method and path); no other path is exempt.
        is_webhook = request.method == "POST" and path == "/api/hooks/workflow"
        if not is_webhook and not is_loopback_client(request):
            resp = JSONResponse({"error": "Flowmerce is in local operator mode and only answers requests from this computer.",
                                 "code": "local_only"}, status_code=403)
        elif path.startswith("/api"):
            denied = None
            if is_webhook:
                request.state.user = None
            elif not config.hosted:
                request.state.user = local_operator()
            elif request.method == "POST" and path == "/api/auth/login":
                # Hosted sign-in: only the frontend gate may call it, and it proves that with the internal secret.
                request.state.user = None
                if not is_internal_call(request):
                    denied = JSONResponse({"error": "Not allowed.", "code": "forbidden"}, status_code=403)
            else:
                # Hosted mode: every other call acts as the person whose session it carries, with their role.
                request.state.user = await run_in_threadpool(load_user, request)
                if request.state.user is None:
                    denied = JSONResponse({"error": "Sign in to continue.", "code": "signed_out"}, status_code=401)
                else:
                    refusal = access_refusal(request.state.user, request.method, path)
                    if refusal:
                        denied = JSONResponse({"error": refusal, "code": "forbidden"}, status_code=403)
            if denied is not None:
                resp = denied
            elif request.method not in ("GET", "HEAD", "OPTIONS") and not path.startswith("/api/hooks/") \
                    and request.headers.get("X-Requested-With") != "blog-ops":
                resp = JSONResponse({"error": "Missing request header.", "code": "csrf"}, status_code=403)
            else:
                resp = await call_next(request)
        else:
            resp = await call_next(request)
        if path.startswith("/api"):
            resp.headers["Cache-Control"] = "no-store"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Referrer-Policy"] = "same-origin"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not path.startswith("/api/docs"):
            resp.headers["Content-Security-Policy"] = CSP
        return resp

    @app.exception_handler(HttpError)
    async def http_error(_request: Request, e: HttpError):
        return JSONResponse({"error": e.message, "code": e.code, "details": e.details}, status_code=e.status)

    @app.exception_handler(RequestValidationError)
    async def bad_request(_request: Request, e: RequestValidationError):
        return JSONResponse({"error": "The request body is not valid JSON.", "code": "bad_request"}, status_code=400)

    @app.exception_handler(Exception)
    async def server_error(request: Request, e: Exception):
        ref = secrets.token_hex(4)
        print(f"[{ref}] {request.method} {request.url.path}\n{traceback.format_exc()}")
        return JSONResponse({"error": f"Something went wrong on the server (ref {ref}). {str(e)[:300]}".strip(), "code": "server_error"}, status_code=500)

    app.include_router(api)
    app.include_router(bundles)  # combined reads (/api/batch, /api/home/page)
    _include_shipping(app)   # must come before the /api catch-all below
    _include_cro(app)        # likewise
    _include_ads(app)        # likewise
    _include_creative(app)   # likewise

    @app.api_route("/api/{rest:path}", methods=["GET", "POST", "PATCH", "PUT", "DELETE"])
    def api_not_found(rest: str):
        raise HttpError(404, "Not found.")

    return app


def _include_shipping(app: FastAPI) -> None:
    """Mount the Shipping module's /api/shipping routes. Kept independent: if the module cannot load,
    SEO still starts and the Shipping pages report the problem."""
    try:
        from ..shipping.api import shipping
    except Exception:  # noqa: BLE001 - a broken optional module must never stop SEO
        print(f"Shipping module not loaded:\n{traceback.format_exc()}")
        return
    app.include_router(shipping)


def _include_cro(app: FastAPI) -> None:
    """Mount the CRO module's /api/cro routes. Kept independent like Shipping: if it cannot load, SEO and
    Shipping still start."""
    try:
        from ..cro.api import cro
    except Exception:  # noqa: BLE001 - a broken optional module must never stop SEO
        print(f"CRO module not loaded:\n{traceback.format_exc()}")
        return
    app.include_router(cro)


def _include_ads(app: FastAPI) -> None:
    """Mount the Ads module's /api/ads routes. Kept independent like CRO: if it cannot load, the rest still starts."""
    try:
        from ..ads.api import ads
    except Exception:  # noqa: BLE001 - a broken optional module must never stop SEO
        print(f"Ads module not loaded:\n{traceback.format_exc()}")
        return
    app.include_router(ads)


def _include_creative(app: FastAPI) -> None:
    """Mount the Creative module's /api/creative routes. Kept independent like the rest."""
    try:
        from ..creative.api import creative
    except Exception:  # noqa: BLE001 - a broken optional module must never stop SEO
        print(f"Creative module not loaded:\n{traceback.format_exc()}")
        return
    app.include_router(creative)


def _start_ads_scheduler() -> None:
    try:
        from ..ads import scheduler as ads_scheduler
        if ads_scheduler.start():
            print("Ads: reading the Meta ad accounts in the background.")
    except Exception:  # noqa: BLE001
        print(f"Ads background job not started:\n{traceback.format_exc()}")


def _start_creative_agent() -> None:
    try:
        from ..creative import agent
        agent.start_background()
    except Exception:  # noqa: BLE001
        print(f"Creative weekly agent not started:\n{traceback.format_exc()}")


def _start_cro_scheduler() -> None:
    try:
        from ..cro import scheduler as cro_scheduler
        if cro_scheduler.start():
            print("CRO: copying Shopify orders and checking alarms in the background.")
    except Exception:  # noqa: BLE001
        print(f"CRO background job not started:\n{traceback.format_exc()}")


def _start_shipping_refresher() -> None:
    try:
        from ..shipping.scheduler import start_refresher
        if start_refresher():
            print("Shipping: refreshing data from Supabase in the background.")
    except Exception:  # noqa: BLE001
        print(f"Shipping refresher not started:\n{traceback.format_exc()}")
    try:
        from ..shipping import mcf_sync
        if mcf_sync.start():
            h, m = mcf_sync.sync_time()
            print(f"Shipping: copying the Amazon MCF sheet into Supabase daily at {h:02d}:{m:02d} IST.")
    except Exception:  # noqa: BLE001
        print(f"Amazon MCF sheet sync not started:\n{traceback.format_exc()}")


def bootstrap_admin() -> None:
    """Make sure an active administrator record exists, because every local request acts as one.

    This runs even when other users already exist. No password is generated, shown, logged or written to a
    file: the record gets a hash that can never verify (LOCAL_OPERATOR_PASSWORD_HASH). ADMIN_PASSWORD is
    ignored. Existing users, any old data/initial-admin.txt and existing sessions are left untouched."""
    if get("SELECT 1 FROM users WHERE role = 'admin' AND active = 1 LIMIT 1"):
        return
    wanted = (config.admin_email or "admin@blog-ops.local").lower()
    email, n = wanted, 1
    while get("SELECT 1 FROM users WHERE email = ?", email):  # emails are unique; never touch an existing record
        n += 1
        email = f"local-operator{'' if n == 2 else n - 1}@flowmerce.local"
    run("INSERT INTO users (email, name, role, password_hash, created_at) VALUES (?,?,?,?,?)",
        email, "Local operator" if email != wanted else "Administrator", "admin", LOCAL_OPERATOR_PASSWORD_HASH, now())
    audit(None, "user.bootstrap_admin", "user", summary=f"{email} (local operator record, no password)")
    print(f"Created the local operator administrator record ({email}). Flowmerce opens without sign-in on this computer.")


def startup(with_scheduler: bool = True) -> FastAPI:
    open_db()
    bootstrap_admin()
    if identity.enabled():
        identity.ensure_tables()
        print("Sign-in: people and their access come from Supabase (schema "
              f"{config.identity_schema}). The owner key does not sign anyone in.")
    elif config.hosted and (config.identity_url or config.identity_key):
        print("Sign-in: FLOWMERCE_SUPABASE_URL and FLOWMERCE_SUPABASE_KEY must both be set to use Supabase; "
              "using Flowmerce's own accounts.")
    swept = sweep_interrupted_runs()
    if swept:
        print(f"Marked {swept} interrupted workflow run(s) as failed.")
    stuck = sweep_stuck_syncs()
    if stuck:
        print(f"Marked {stuck} integration sync(s) left 'syncing' by an earlier server as interrupted.")
    if with_scheduler and config.scheduler:
        start_scheduler()
    app = create_app()
    if with_scheduler:
        ai_jobs.start_runner()   # recovers interrupted AI jobs, then works through the queue; does nothing when AI execution is disabled
        app.router.add_event_handler("shutdown", ai_jobs.stop_runner)   # graceful: finish or hand back running jobs
        _start_shipping_refresher()
        _start_cro_scheduler()
        _start_ads_scheduler()
        _start_creative_agent()
    return app

"""GET /api/batch (seo/bundles.py): several existing GET routes in one request. No network."""

from __future__ import annotations

from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient

from flowmerce.modules.seo.bundles import bundles
from flowmerce.modules.seo.util import HttpError

_demo = APIRouter(prefix="/api")


@_demo.get("/demo/echo")
def _echo(request: Request, brand: str = "ridhi", days: str = "28") -> dict[str, str]:
    return {"brand": brand, "days": days, "who": getattr(request.state, "user", None) or ""}


@_demo.get("/demo/item/{item_id}")
def _item(item_id: str) -> dict[str, str]:
    return {"id": item_id}


@_demo.get("/demo/fail")
def _fail() -> dict[str, str]:
    raise HttpError(503, "Shopify is not connected.", "not_configured")


@_demo.get("/demo/crash")
def _crash() -> dict[str, str]:
    raise RuntimeError("boom")


def _client() -> TestClient:
    app = FastAPI()

    @app.middleware("http")
    async def user(request: Request, call_next):  # type: ignore[no-untyped-def]
        request.state.user = "admin"
        return await call_next(request)

    @app.exception_handler(HttpError)
    async def http_error(_request: Request, e: HttpError) -> JSONResponse:  # as seo/app.py
        return JSONResponse({"error": e.message, "code": e.code}, status_code=e.status)

    app.include_router(bundles)
    app.include_router(_demo)
    return TestClient(app)


def test_each_part_is_its_own_routes_answer() -> None:
    r = _client().get(
        "/api/batch",
        params={"a": "/demo/echo?brand=cpc&days=7", "b": "/demo/echo", "c": "/demo/item/42"},
    )
    assert r.status_code == 200
    assert r.json() == {
        "a": {"brand": "cpc", "days": "7", "who": "admin"},  # the signed-in user reaches each part
        "b": {"brand": "ridhi", "days": "28", "who": "admin"},  # the route's own defaults
        "c": {"id": "42"},
    }


def test_a_failing_part_fails_alone() -> None:
    r = _client().get(
        "/api/batch",
        params={"ok": "/demo/echo", "down": "/demo/fail", "bad": "/demo/crash", "none": "/nope"},
    )
    assert r.status_code == 200
    d = r.json()
    assert d["ok"]["brand"] == "ridhi"
    assert d["down"] == {
        "__error": {"status": 503, "error": "Shopify is not connected.", "code": "not_configured"}
    }
    assert d["bad"]["__error"]["status"] == 500 and d["bad"]["__error"]["code"] == "server_error"
    assert d["none"]["__error"]["status"] == 404


def test_batch_refuses_itself_and_empty_or_oversized_requests() -> None:
    c = _client()
    assert (
        c.get("/api/batch", params={"x": "/batch?y=/demo/echo"}).json()["x"]["__error"]["status"]
        == 400
    )
    assert c.get("/api/batch").status_code == 400
    too_many = {f"p{i}": "/demo/echo" for i in range(25)}
    assert c.get("/api/batch", params=too_many).status_code == 400

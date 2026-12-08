"""Security tests: payload caps, safe URLs, strict validation, CORS, rate limits,
no stack traces, envelope shape."""

from __future__ import annotations

from fastapi import Request
from fastapi.testclient import TestClient
from slowapi.errors import RateLimitExceeded

from app.core.errors import error_body, rate_limit_handler


def test_oversized_request_rejected(env):
    big = b"x" * (1_100_000)
    res = env.client.post(
        "/api/v1/auth/register-agency",
        content=big,
        headers={**env.headers(), "Content-Type": "application/json"},
    )
    assert res.status_code == 413
    assert res.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"


def test_agency_patch_rejects_unsafe_urls(env):
    from tests.fakes import make_agency_doc

    env.agencies.store["agU"] = make_agency_doc("agU", owner_id="ownU")
    token = env.register_user("ownU", role="agencyAdmin", agency_id="agU")
    for bad in ("javascript:alert(1)", "data:text/html,x", "http://insecure.example"):
        res = env.client.patch(
            "/api/v1/agencies/me", json={"website": bad}, headers=env.headers(token)
        )
        assert res.status_code == 422, bad
        assert res.json()["error"]["code"] == "INVALID_URL"
    # javascript: never lands in the record
    assert not str(env.agencies.store["agU"].get("website") or "").startswith("javascript:")


def test_validation_error_envelope_no_stacktrace(env):
    token = env.register_user("v1", role=None, create_doc=False)
    res = env.client.post(
        "/api/v1/auth/register-agency",
        json={"agencyName": 123, "tosAccepted": "yes"},  # wrong types
        headers=env.headers(token),
    )
    assert res.status_code == 422
    body = res.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert isinstance(body["error"]["details"], list)
    assert "Traceback" not in res.text
    assert "pydantic" not in res.text.lower()


def test_cors_allowlist(env):
    res = env.client.options(
        "/api/v1/health",
        headers={
            **env.headers(),
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res.headers.get("access-control-allow-origin") == "http://localhost:5173"

    res2 = env.client.options(
        "/api/v1/health",
        headers={
            **env.headers(),
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert res2.headers.get("access-control-allow-origin") != "https://evil.example"


def test_rate_limit_returns_429_envelope(env):
    """10 auth requests/minute per IP; the 11th is rejected with the error envelope."""
    token = env.register_user("rl", role=None, create_doc=False, email="rl@x.com")
    payload = {"agencyName": "Rate Limit Co", "tosAccepted": True}
    statuses = []
    for _ in range(11):
        res = env.client.post(
            "/api/v1/auth/register-agency", json=payload, headers=env.headers(token)
        )
        statuses.append(res.status_code)
    assert 429 in statuses
    last = env.client.post(
        "/api/v1/auth/register-agency", json=payload, headers=env.headers(token)
    )
    assert last.status_code == 429
    body = last.json()
    assert body["error"]["code"] == "RATE_LIMITED"
    assert last.headers.get("Retry-After")


def test_unhandled_error_returns_clean_500(env):
    class BoomRepo:
        def get_by_uid(self, uid):
            raise RuntimeError("internal secret detail: /etc/passwd")

        def get_by_id(self, aid):
            raise RuntimeError("boom")

    def boom():
        return BoomRepo()

    from app.core.deps import get_agency_repository, get_user_repository

    env.app.dependency_overrides[get_user_repository] = boom
    env.app.dependency_overrides[get_agency_repository] = boom
    token = env.register_user("boomuser", role="agencyAdmin", agency_id="agBoom")
    env.add_agency("agBoom")

    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 500
    body = res.json()
    assert body["error"]["code"] == "INTERNAL_ERROR"
    assert "Traceback" not in res.text
    assert "internal secret detail" not in res.text


async def test_rate_limit_handler_shape():
    from limits import parse_many
    from slowapi.wrappers import Limit

    request = Request(
        {
            "type": "http",
            "method": "POST",
            "path": "/api/v1/auth/x",
            "headers": [],
            "query_string": b"",
            "client": ("1.2.3.4", 12345),
        }
    )
    limit = Limit(
        parse_many("1/minute")[0],
        key_func=lambda: "k",
        scope=None,
        per_method=False,
        methods=None,
        error_message=None,
        exempt_when=None,
        cost=1,
        override_defaults=True,
    )
    exc = RateLimitExceeded(limit)
    response = await rate_limit_handler(request, exc)
    assert response.status_code == 429
    assert response.body.decode().count("RATE_LIMITED") == 1


def test_error_body_shape():
    body = error_body("SOME_CODE", "msg", {"a": 1}, "rid-1")
    assert body == {
        "error": {"code": "SOME_CODE", "message": "msg", "request_id": "rid-1", "details": {"a": 1}}
    }


def test_docs_disabled_flag_respected():
    from app.core.config import Settings
    from app.main import create_app

    app = create_app(Settings(_env_file=None, app_env="test", docs_enabled=False))
    client = TestClient(app)
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404

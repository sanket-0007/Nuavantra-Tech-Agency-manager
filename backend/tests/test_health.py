"""Health endpoint, security headers, error envelope basics."""

from __future__ import annotations


def test_health_ok(env):
    res = env.client.get("/api/v1/health", headers=env.headers())
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["service"] == "nuavantra-tech-api"
    assert body["env"] == "test"


def test_security_headers_present(env):
    res = env.client.get("/api/v1/health", headers=env.headers())
    assert res.headers["X-Content-Type-Options"] == "nosniff"
    assert res.headers["X-Frame-Options"] == "DENY"
    assert res.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert "frame-ancestors 'none'" in res.headers["Content-Security-Policy"]
    assert res.headers.get("X-Request-Id")


def test_request_id_echoed(env):
    res = env.client.get("/api/v1/health", headers={**env.headers(), "X-Request-Id": "abc123"})
    assert res.headers["X-Request-Id"] == "abc123"


def test_not_found_uses_error_envelope(env):
    res = env.client.get("/api/v1/nope", headers=env.headers())
    assert res.status_code == 404
    body = res.json()
    assert body["error"]["code"] in ("NOT_FOUND", "HTTP_ERROR")
    assert "message" in body["error"]


def test_missing_token_returns_401_envelope(env):
    res = env.client.get("/api/v1/auth/me", headers=env.headers())
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "MISSING_TOKEN"

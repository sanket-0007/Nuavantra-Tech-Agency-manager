"""Firebase App Check gate (reCAPTCHA v3 on the web client).

Enforcement is opt-in (`APP_CHECK_ENFORCED`); a *presented* token is always
verified so garbage tokens are never trusted, even with enforcement off.
"""

from __future__ import annotations

import pytest

from app.core.app_check import set_app_check_verifier
from app.core.errors import AppError


@pytest.fixture()
def enforced(monkeypatch):
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "app_check_enforced", True)
    yield s


@pytest.fixture()
def fake_verifier():
    calls: list[str] = []

    def _ok(token: str) -> None:
        calls.append(token)

    set_app_check_verifier(_ok)
    yield calls
    set_app_check_verifier(None)


def test_enforced_requires_header(env, enforced):
    res = env.client.get("/api/v1/health")
    assert res.status_code == 200  # health exempt for uptime probes

    # no auth either — App Check gate must fire first with 403
    res = env.client.get("/api/v1/announcements", headers=env.headers(None))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "APP_CHECK_REQUIRED"


def test_enforced_rejects_invalid_token(env, enforced):
    def _bad(token: str) -> None:
        raise AppError("APP_CHECK_TOKEN_INVALID", "App Check verification failed.", 403)

    set_app_check_verifier(_bad)
    try:
        res = env.client.get("/api/v1/announcements", headers={"X-Firebase-AppCheck": "junk"})
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "APP_CHECK_TOKEN_INVALID"
    finally:
        set_app_check_verifier(None)


def test_enforced_accepts_valid_token(env, enforced, fake_verifier):
    res = env.client.get(
        "/api/v1/announcements", headers={"X-Firebase-AppCheck": "good-token"}
    )
    # gate passed (401/403 from auth is fine — the point is no APP_CHECK error)
    assert res.json().get("error", {}).get("code") not in (
        "APP_CHECK_REQUIRED",
        "APP_CHECK_TOKEN_INVALID",
    )
    assert fake_verifier == ["good-token"]


def test_not_enforced_passes_without_header(env):
    from app.core.config import get_settings

    assert get_settings().app_check_enforced is False
    res = env.client.get("/api/v1/announcements", headers=env.headers(None))
    assert res.json().get("error", {}).get("code") != "APP_CHECK_REQUIRED"


def test_presented_token_verified_even_when_not_enforced(env):
    def _bad(token: str) -> None:
        raise AppError("APP_CHECK_TOKEN_INVALID", "App Check verification failed.", 403)

    set_app_check_verifier(_bad)
    try:
        res = env.client.get(
            "/api/v1/announcements", headers={"X-Firebase-AppCheck": "junk"}
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "APP_CHECK_TOKEN_INVALID"
    finally:
        set_app_check_verifier(None)

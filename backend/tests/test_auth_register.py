"""Agency owner registration flow (POST /auth/register-agency)."""

from __future__ import annotations


def _register(env, token, **extra):
    payload = {"agencyName": "Bright Growth Agency", "tosAccepted": True, **extra}
    return env.client.post(
        "/api/v1/auth/register-agency", json=payload, headers=env.headers(token)
    )


def test_register_creates_agency_and_owner(env):
    token = env.register_user("owner1", role=None, create_doc=False, email="owner@bright.com")
    res = _register(env, token, displayName="Priya Owner")
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["agency"]["name"] == "Bright Growth Agency"
    assert body["agency"]["status"] == "active"
    assert body["user"]["role"] == "agencyAdmin"
    assert body["user"]["email"] == "owner@bright.com"

    # Server-side state
    user = env.users.store["owner1"]
    assert user["role"] == "agencyAdmin"
    agency_id = user["agencyId"]
    assert env.agencies.store[agency_id]["ownerId"] == "owner1"

    # Custom claims written only by the backend
    assert any(c[0] == "owner1" and c[1] == "agencyAdmin" for c in env.claims.calls)

    # Audit trail
    assert any(e["action"] == "agency.registered" for e in env.audit.platform_logs)


def test_register_requires_verified_email(env):
    token = env.register_user("owner2", role=None, create_doc=False, email_verified=False)
    res = _register(env, token)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


def test_register_requires_token(env):
    res = _register(env, None)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "MISSING_TOKEN"


def test_register_rejects_invalid_token(env):
    res = env.client.post(
        "/api/v1/auth/register-agency",
        json={"agencyName": "X Agency", "tosAccepted": True},
        headers=env.headers("forged-token"),
    )
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "INVALID_TOKEN"


def test_register_revoked_token_rejected(env):
    token = env.register_user("owner3", role=None, create_doc=False)
    env.verifier.revoked.add("owner3")
    res = _register(env, token)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "TOKEN_REVOKED"


def test_register_requires_tos(env):
    token = env.register_user("owner4", role=None, create_doc=False)
    res = _register(env, token, tosAccepted=False)
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_register_forbids_extra_fields(env):
    token = env.register_user("owner5", role=None, create_doc=False)
    res = _register(env, token, role="superAdmin")  # privilege-escalation attempt
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "VALIDATION_ERROR"


def test_register_twice_conflicts(env):
    token = env.register_user("owner6", role=None, create_doc=False)
    assert _register(env, token).status_code == 201
    res = _register(env, token, agencyName="Second Attempt")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "ALREADY_REGISTERED"


def test_register_respects_manual_approval_setting(env):
    env.platform.settings["manualAgencyApproval"] = True
    token = env.register_user("owner7", role=None, create_doc=False)
    res = _register(env, token)
    assert res.status_code == 201
    assert res.json()["agency"]["status"] == "pending"


def test_register_blocked_when_signups_disabled(env):
    env.platform.settings["signupsEnabled"] = False
    token = env.register_user("owner8", role=None, create_doc=False)
    res = _register(env, token)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "SIGNUPS_DISABLED"


def test_register_rejects_unsafe_website(env):
    token = env.register_user("owner9", role=None, create_doc=False)
    res = _register(env, token, website="javascript:alert(1)")
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "INVALID_URL"


def test_register_accepts_https_website(env):
    token = env.register_user("owner10", role=None, create_doc=False)
    res = _register(env, token, website="https://brightgrowth.example")
    assert res.status_code == 201
    assert res.json()["agency"]["website"] == "https://brightgrowth.example"

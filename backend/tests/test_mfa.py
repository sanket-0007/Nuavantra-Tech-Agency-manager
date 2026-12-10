"""TOTP MFA: setup, verify (returns recovery codes once), challenge window,
recovery codes single-use, superAdmin gating."""

from __future__ import annotations

import pyotp


def _admin_with_agency(env, uid="adminM", agency="agM"):
    token = env.register_user(uid, role="agencyAdmin", agency_id=agency)
    env.add_agency(agency, owner_id=uid)
    return token


def test_setup_returns_secret_and_url(env):
    token = _admin_with_agency(env)
    res = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body["secret"]) >= 32
    assert body["otpauthUrl"].startswith("otpauth://totp/")
    # secret is stored encrypted, not plaintext
    stored = env.users.store["adminM"]
    assert stored["mfaSecretEncrypted"]
    assert body["secret"] not in repr(stored)
    assert stored["mfaEnabled"] is False  # not enabled until verify


def test_employee_cannot_setup_mfa(env):
    env.add_agency("agM2")
    token = env.register_user("empM", role="employee", agency_id="agM2")
    res = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token))
    assert res.status_code == 403


def test_verify_wrong_code_rejected(env):
    token = _admin_with_agency(env)
    env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token))
    res = env.client.post(
        "/api/v1/auth/mfa/verify", json={"code": "000000"}, headers=env.headers(token)
    )
    assert res.status_code == 401
    assert env.users.store["adminM"]["mfaEnabled"] is False


def test_verify_correct_code_enables_and_returns_recovery_codes(env):
    token = _admin_with_agency(env)
    secret = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token)).json()["secret"]
    code = pyotp.TOTP(secret).now()
    res = env.client.post("/api/v1/auth/mfa/verify", json={"code": code}, headers=env.headers(token))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["enabled"] is True
    assert len(body["recoveryCodes"]) == 10
    stored = env.users.store["adminM"]
    assert stored["mfaEnabled"] is True
    # recovery codes stored hashed only
    assert body["recoveryCodes"][0] not in repr(stored)
    assert len(stored["mfaRecoveryHashes"]) == 10


def test_challenge_opens_fresh_window(env):
    token = _admin_with_agency(env)
    secret = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token)).json()["secret"]
    pyotp.TOTP(secret).verify(pyotp.TOTP(secret).now())  # warm-up second boundary
    env.client.post(
        "/api/v1/auth/mfa/verify",
        json={"code": pyotp.TOTP(secret).now()},
        headers=env.headers(token),
    )
    # invalidate freshness, then challenge again
    env.users.store["adminM"]["mfaVerifiedAt"] = None
    res = env.client.post(
        "/api/v1/auth/mfa/challenge",
        json={"code": pyotp.TOTP(secret).now()},
        headers=env.headers(token),
    )
    assert res.status_code == 200, res.text
    assert res.json()["verified"] is True
    assert env.users.store["adminM"]["mfaVerifiedAt"] is not None


def test_challenge_accepts_recovery_code_once(env):
    token = _admin_with_agency(env)
    secret = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token)).json()["secret"]
    codes = env.client.post(
        "/api/v1/auth/mfa/verify",
        json={"code": pyotp.TOTP(secret).now()},
        headers=env.headers(token),
    ).json()["recoveryCodes"]

    env.users.store["adminM"]["mfaVerifiedAt"] = None
    res = env.client.post(
        "/api/v1/auth/mfa/challenge", json={"code": codes[0]}, headers=env.headers(token)
    )
    assert res.status_code == 200

    # same recovery code cannot be reused
    env.users.store["adminM"]["mfaVerifiedAt"] = None
    res2 = env.client.post(
        "/api/v1/auth/mfa/challenge", json={"code": codes[0]}, headers=env.headers(token)
    )
    assert res2.status_code == 401


def test_challenge_wrong_code_rejected(env):
    token = _admin_with_agency(env)
    secret = env.client.post("/api/v1/auth/mfa/setup", headers=env.headers(token)).json()["secret"]
    env.client.post(
        "/api/v1/auth/mfa/verify",
        json={"code": pyotp.TOTP(secret).now()},
        headers=env.headers(token),
    )
    res = env.client.post(
        "/api/v1/auth/mfa/challenge", json={"code": "999999"}, headers=env.headers(token)
    )
    assert res.status_code == 401

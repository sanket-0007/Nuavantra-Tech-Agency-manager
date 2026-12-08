"""Invite lifecycle: create (hashed token), list scoped, revoke, accept (single use),
email match, expiry, cross-tenant denial."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.services.auth_service import hash_token


def _owner_with_agency(env, uid="owner1", agency="agency1", email=None):
    token = env.register_user(uid, role="agencyAdmin", agency_id=agency, email=email)
    env.add_agency(agency, owner_id=uid)
    return token, agency


def _create_invite(env, owner_token, email="newbie@agency.com", **extra):
    return env.client.post(
        "/api/v1/invites",
        json={"email": email, "jobTitle": "Graphic Designer", **extra},
        headers=env.headers(owner_token),
    )


def test_invite_created_with_hashed_single_use_token(env):
    owner_token, agency = _owner_with_agency(env)
    res = _create_invite(env, owner_token)
    assert res.status_code == 201, res.text
    body = res.json()
    token = body["token"]
    assert len(token) >= 32
    assert body["joinPath"] == f"/join/{token}"

    # stored doc id + tokenHash are the SHA-256; raw token stored nowhere
    th = hash_token(token)
    stored = env.invites.store.get(th)
    assert stored is not None
    assert stored["tokenHash"] == th
    assert token not in repr(stored)
    assert stored["agencyId"] == agency
    assert stored["status"] == "pending"
    assert stored["expiresAt"] > datetime.now(UTC)


def test_invite_requires_invite_permission(env):
    owner_token, _ = _owner_with_agency(env, uid="o2", agency="a2")
    emp_token = env.register_user("emp2", role="employee", agency_id="a2")
    res = _create_invite(env, emp_token)
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_invite_list_is_tenant_scoped(env):
    owner_a, _ = _owner_with_agency(env, uid="oa", agency="aa")
    owner_b, _ = _owner_with_agency(env, uid="ob", agency="ab")
    _create_invite(env, owner_a, email="a1@x.com")
    _create_invite(env, owner_b, email="b1@x.com")

    res = env.client.get("/api/v1/invites", headers=env.headers(owner_a))
    assert res.status_code == 200
    emails = [i["email"] for i in res.json()["items"]]
    assert emails == ["a1@x.com"]  # agency B's invite invisible to A


def test_invite_revoke(env):
    owner_token, _ = _owner_with_agency(env, uid="o3", agency="a3")
    invite_id = _create_invite(env, owner_token).json()["id"]
    res = env.client.delete(f"/api/v1/invites/{invite_id}", headers=env.headers(owner_token))
    assert res.status_code == 200
    assert env.invites.store[invite_id]["status"] == "revoked"
    # second revoke → conflict
    res2 = env.client.delete(f"/api/v1/invites/{invite_id}", headers=env.headers(owner_token))
    assert res2.status_code == 409


def test_accept_invite_happy_path(env):
    owner_token, agency = _owner_with_agency(env, uid="o4", agency="a4")
    invite_token = _create_invite(env, owner_token, email="designer@a4.com").json()["token"]

    emp_token = env.register_user(
        "newemp", role=None, create_doc=False, email="designer@a4.com"
    )
    res = env.client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite_token},
        headers=env.headers(emp_token),
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["user"]["role"] == "employee"
    assert body["agency"]["id"] == agency

    user = env.users.store["newemp"]
    assert user["role"] == "employee"
    assert user["agencyId"] == agency
    assert user["jobTitle"] == "Graphic Designer"
    # claims set to employee/agency
    assert any(c[0] == "newemp" and c[1] == "employee" and c[2] == agency for c in env.claims.calls)
    # invite consumed
    th = hash_token(invite_token)
    assert env.invites.store[th]["status"] == "used"
    assert env.invites.store[th]["usedBy"] == "newemp"


def test_accept_invite_single_use(env):
    owner_token, _ = _owner_with_agency(env, uid="o5", agency="a5")
    invite_token = _create_invite(env, owner_token, email="one@a5.com").json()["token"]
    emp1 = env.register_user("e5a", role=None, create_doc=False, email="one@a5.com")
    assert (
        env.client.post(
            "/api/v1/auth/accept-invite", json={"token": invite_token}, headers=env.headers(emp1)
        ).status_code
        == 200
    )
    emp2 = env.register_user("e5b", role=None, create_doc=False, email="one@a5.com")
    res = env.client.post(
        "/api/v1/auth/accept-invite", json={"token": invite_token}, headers=env.headers(emp2)
    )
    assert res.status_code in (404, 410)
    assert "e5b" not in env.users.store  # second user got nothing


def test_accept_invite_email_mismatch(env):
    owner_token, _ = _owner_with_agency(env, uid="o6", agency="a6")
    invite_token = _create_invite(env, owner_token, email="intended@a6.com").json()["token"]
    attacker = env.register_user("evil", role=None, create_doc=False, email="attacker@evil.com")
    res = env.client.post(
        "/api/v1/auth/accept-invite", json={"token": invite_token}, headers=env.headers(attacker)
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "INVITE_EMAIL_MISMATCH"
    assert "evil" not in env.users.store


def test_accept_invite_expired(env):
    owner_token, _ = _owner_with_agency(env, uid="o7", agency="a7")
    invite_token = _create_invite(env, owner_token, email="late@a7.com").json()["token"]
    th = hash_token(invite_token)
    env.invites.store[th]["expiresAt"] = datetime.now(UTC) - timedelta(days=1)
    emp = env.register_user("late", role=None, create_doc=False, email="late@a7.com")
    res = env.client.post(
        "/api/v1/auth/accept-invite", json={"token": invite_token}, headers=env.headers(emp)
    )
    assert res.status_code == 410
    assert res.json()["error"]["code"] == "INVITE_EXPIRED"


def test_accept_invite_unknown_token(env):
    emp = env.register_user("nobody", role=None, create_doc=False)
    res = env.client.post(
        "/api/v1/auth/accept-invite",
        json={"token": "a" * 43},
        headers=env.headers(emp),
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "INVITE_NOT_FOUND"


def test_invite_respects_employee_limit(env):
    from tests.fakes import make_user_doc

    owner_token, _ = _owner_with_agency(env, uid="o8", agency="a8")
    env.agencies.store["a8"]["limits"] = {"maxEmployees": 1, "maxClients": 10}
    env.users.store["emp8"] = make_user_doc("emp8", agency_id="a8", role="employee")
    res = _create_invite(env, owner_token)
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "EMPLOYEE_LIMIT_REACHED"

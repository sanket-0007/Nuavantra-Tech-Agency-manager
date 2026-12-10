"""GET /auth/me + status gates: email verification, disabled user, suspended/pending
agency, stale claims, NOT_REGISTERED."""

from __future__ import annotations


def _seed_agency_owner(env, uid="ownerA", agency="agencyA", **kwargs):
    token = env.register_user(uid, role="agencyAdmin", agency_id=agency, **kwargs)
    env.add_agency(agency, owner_id=uid)
    return token


def test_me_returns_profile_and_permissions(env):
    token = _seed_agency_owner(env)
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["uid"] == "ownerA"
    assert body["user"]["role"] == "agencyAdmin"
    assert body["agency"]["id"] == "agencyA"
    assert "agency:update" in body["permissions"]
    assert "platform:manage" not in body["permissions"]  # privacy rule


def test_me_not_registered_for_roleless_user(env):
    token = env.register_user("ghost", role=None, create_doc=False)
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "NOT_REGISTERED"


def test_me_requires_verified_email(env):
    token = _seed_agency_owner(env, uid="ownerB", agency="agencyB", email_verified=False)
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "EMAIL_NOT_VERIFIED"


def test_disabled_user_blocked(env):
    token = _seed_agency_owner(env, uid="ownerC", agency="agencyC")
    env.users.store["ownerC"]["status"] = "disabled"
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "ACCOUNT_DISABLED"


def test_suspended_agency_blocked_immediately(env):
    token = _seed_agency_owner(env, uid="ownerD", agency="agencyD")
    env.agencies.store["agencyD"]["status"] = "suspended"
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "AGENCY_SUSPENDED"


def test_pending_agency_blocked(env):
    token = _seed_agency_owner(env, uid="ownerE", agency="agencyE")
    env.agencies.store["agencyE"]["status"] = "pending"
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "AGENCY_PENDING"


def test_stale_claims_rejected_after_role_change(env):
    """Doc says employee, token still carries agencyAdmin → deny until re-login."""
    token = env.register_user("stale1", role="agencyAdmin", agency_id="agencyF")
    env.add_agency("agencyF")
    env.users.store["stale1"]["role"] = "employee"  # server-side change, claims not yet synced
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "INVALID_CLAIMS"


def test_missing_agency_document_blocked(env):
    token = env.register_user("ownerG", role="agencyAdmin", agency_id="agencyG")
    # no agency doc created
    res = env.client.get("/api/v1/auth/me", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "AGENCY_NOT_FOUND"


def test_logout_event_recorded(env):
    token = _seed_agency_owner(env, uid="ownerH", agency="agencyH")
    res = env.client.post(
        "/api/v1/auth/logout-event", json={"client": "web"}, headers=env.headers(token)
    )
    assert res.status_code == 200
    assert env.users.store["ownerH"].get("lastLogoutAt") is not None
    assert any(
        e["action"] == "auth.logout"
        for e in env.audit.activity_logs.get("agencyH", [])
    )


def test_employee_permission_toggle_grants_and_revokes(env):
    """Owner toggles a permission on the employee → access follows the toggle."""
    from tests.fakes import make_user_doc

    env.add_agency("agencyI")
    token = env.register_user("emp1", role="employee", agency_id="agencyI", create_doc=False)
    env.verifier.set_claims_for(token, "employee", "agencyI")

    # Default: employees cannot create invites
    env.users.store["emp1"] = make_user_doc("emp1", agency_id="agencyI", role="employee")
    res = env.client.post(
        "/api/v1/invites", json={"email": "x@y.com"}, headers=env.headers(token)
    )
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"

    # Owner flips the toggle → allowed
    env.users.store["emp1"]["permissions"] = {"employees:invite": True}
    res2 = env.client.post(
        "/api/v1/invites", json={"email": "z@y.com"}, headers=env.headers(token)
    )
    assert res2.status_code == 201

    # Owner revokes it → denied again
    env.users.store["emp1"]["permissions"] = {"employees:invite": False}
    res3 = env.client.post(
        "/api/v1/invites", json={"email": "q@y.com"}, headers=env.headers(token)
    )
    assert res3.status_code == 403

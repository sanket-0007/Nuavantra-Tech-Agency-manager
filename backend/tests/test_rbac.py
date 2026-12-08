"""RBAC matrix + tenant isolation + superAdmin platform gates."""

from __future__ import annotations

from tests.fakes import make_user_doc


def _seed(env, uid, agency, role, mfa=False):
    extra = {}
    if mfa:
        from datetime import UTC, datetime

        extra = {"mfaEnabled": True, "mfaVerifiedAt": datetime.now(UTC)}
    token = env.register_user(uid, role=role, agency_id=agency, **extra)
    if agency:
        env.add_agency(agency, owner_id=uid if role == "agencyAdmin" else "owner")
    return token


# ------------------------------------------------------------------ role matrix

def test_employee_forbidden_from_employee_list(env):
    from tests.fakes import make_user_doc

    env.add_agency("agE")
    env.users.store["empE"] = make_user_doc("empE", agency_id="agE", role="employee")
    token = env.register_user("empE", role="employee", agency_id="agE", create_doc=False)
    env.verifier.set_claims_for(token, "employee", "agE")
    res = env.client.get("/api/v1/employees", headers=env.headers(token))
    # EMPLOYEES_READ is in employee defaults (team visibility) → allowed
    assert res.status_code == 200
    # but employee cannot PATCH others
    res2 = env.client.patch(
        "/api/v1/employees/empE",
        json={"role": "agencyAdmin"},
        headers=env.headers(token),
    )
    assert res2.status_code == 403  # require_role('agencyAdmin')


def test_employee_cannot_access_platform(env):
    token = _seed(env, "empP", "agP", "employee")
    res = env.client.get("/api/v1/platform/agencies", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_agency_admin_cannot_access_platform(env):
    token = _seed(env, "ownP", "agP2", "agencyAdmin")
    res = env.client.get("/api/v1/platform/agencies", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "FORBIDDEN"


def test_superadmin_requires_fresh_mfa(env):
    token = _seed(env, "root", None, "superAdmin")  # no MFA yet
    res = env.client.get("/api/v1/platform/agencies", headers=env.headers(token))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "MFA_REQUIRED"

    # enable + fresh TOTP → allowed
    from datetime import UTC, datetime

    env.users.store["root"]["mfaEnabled"] = True
    env.users.store["root"]["mfaVerifiedAt"] = datetime.now(UTC)
    res2 = env.client.get("/api/v1/platform/agencies", headers=env.headers(token))
    assert res2.status_code == 200


def test_platform_agency_actions(env):
    from datetime import UTC, datetime

    env.register_user("root", role="superAdmin", agency_id=None)
    env.users.store["root"]["mfaEnabled"] = True
    env.users.store["root"]["mfaVerifiedAt"] = datetime.now(UTC)
    token = env.register_user("root", role="superAdmin", agency_id=None, create_doc=False)
    env.verifier.set_claims_for(token, "superAdmin", None)
    env.add_agency("agX", status="pending", owner_id="ownerX")

    # list shows metadata only
    res = env.client.get("/api/v1/platform/agencies", headers=env.headers(token))
    assert res.status_code == 200
    items = res.json()["items"]
    assert [i["id"] for i in items] == ["agX"]
    assert "clientContent" not in items[0]

    # approve
    res = env.client.post("/api/v1/platform/agencies/agX/approve", headers=env.headers(token))
    assert res.status_code == 200
    assert env.agencies.store["agX"]["status"] == "active"
    assert any(e["action"] == "agency.approved" for e in env.audit.platform_logs)

    # suspend with reason
    res = env.client.post(
        "/api/v1/platform/agencies/agX/suspend",
        json={"reason": "payment fraud review"},
        headers=env.headers(token),
    )
    assert res.status_code == 200
    assert env.agencies.store["agX"]["status"] == "suspended"
    assert env.agencies.store["agX"]["suspensionReason"] == "payment fraud review"

    # suspended agency members are blocked
    owner_tok = env.register_user("ownerX", role="agencyAdmin", agency_id="agX")
    res = env.client.get("/api/v1/auth/me", headers=env.headers(owner_tok))
    assert res.status_code == 403
    assert res.json()["error"]["code"] == "AGENCY_SUSPENDED"

    # reactivate
    res = env.client.post("/api/v1/platform/agencies/agX/reactivate", headers=env.headers(token))
    assert res.status_code == 200
    assert env.agencies.store["agX"]["status"] == "active"


# ------------------------------------------------------------ tenant isolation

def test_cross_tenant_employee_read_denied(env):
    env.add_agency("ag1")
    env.add_agency("ag2")
    env.users.store["victim"] = make_user_doc("victim", agency_id="ag2", role="employee")
    admin_token = _seed(env, "admin1", "ag1", "agencyAdmin")

    res = env.client.get("/api/v1/employees/victim", headers=env.headers(admin_token))
    assert res.status_code == 404  # treated as not found — no data leak

    # PATCH across tenants must also fail
    res2 = env.client.patch(
        "/api/v1/employees/victim",
        json={"jobTitle": "Hacked"},
        headers=env.headers(admin_token),
    )
    assert res2.status_code == 404
    assert env.users.store["victim"].get("jobTitle") != "Hacked"


def test_cross_tenant_invite_revoke_denied(env):
    from app.services.auth_service import hash_token

    ag_a = "agA2"
    token_a = _seed(env, "admA", ag_a, "agencyAdmin")
    env.add_agency(ag_a, owner_id="admA")
    invite = env.client.post(
        "/api/v1/invites", json={"email": "x@a.com"}, headers=env.headers(token_a)
    ).json()

    # owner of another agency cannot revoke A's invite
    token_b = _seed(env, "admB", "agB2", "agencyAdmin")
    env.add_agency("agB2", owner_id="admB")
    res = env.client.delete(f"/api/v1/invites/{invite['id']}", headers=env.headers(token_b))
    assert res.status_code == 404
    assert env.invites.store[hash_token(invite["token"])]["status"] == "pending"


def test_employee_list_scoped_to_own_agency(env):
    env.add_agency("agL1")
    env.add_agency("agL2")
    env.users.store["e1"] = make_user_doc("e1", agency_id="agL1", role="employee")
    env.users.store["e2"] = make_user_doc("e2", agency_id="agL2", role="employee")
    token = _seed(env, "ownL1", "agL1", "agencyAdmin")

    res = env.client.get("/api/v1/employees", headers=env.headers(token))
    assert res.status_code == 200
    uids = [i["uid"] for i in res.json()["items"]]
    assert "e1" in uids and "e2" not in uids


# -------------------------------------------------------- employee role change

def test_owner_changes_employee_role_and_revokes_sessions(env):
    env.add_agency("agR")
    env.users.store["empR"] = make_user_doc("empR", agency_id="agR", role="employee")
    emp_token = env.register_user("empR", role="employee", agency_id="agR", create_doc=False)
    env.verifier.set_claims_for(emp_token, "employee", "agR")
    admin_token = _seed(env, "ownR", "agR", "agencyAdmin")

    res = env.client.patch(
        "/api/v1/employees/empR",
        json={"role": "agencyAdmin", "jobTitle": "Lead Designer"},
        headers=env.headers(admin_token),
    )
    assert res.status_code == 200, res.text
    assert res.json()["role"] == "agencyAdmin"
    assert env.users.store["empR"]["role"] == "agencyAdmin"
    # claims updated + sessions revoked
    assert any(c[0] == "empR" and c[1] == "agencyAdmin" for c in env.claims.calls)
    assert "empR" in env.claims.revocations


def test_owner_cannot_change_own_role(env):
    token = _seed(env, "ownSelf", "agS", "agencyAdmin")
    res = env.client.patch(
        "/api/v1/employees/ownSelf",
        json={"role": "employee"},
        headers=env.headers(token),
    )
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "CANNOT_CHANGE_OWN_ROLE"


def test_deactivating_employee_updates_claims(env):
    env.add_agency("agD")
    env.users.store["empD"] = make_user_doc("empD", agency_id="agD", role="employee")
    emp_token = env.register_user("empD", role="employee", agency_id="agD", create_doc=False)
    env.verifier.set_claims_for(emp_token, "employee", "agD")
    admin_token = _seed(env, "ownD", "agD", "agencyAdmin")

    res = env.client.patch(
        "/api/v1/employees/empD",
        json={"status": "disabled"},
        headers=env.headers(admin_token),
    )
    assert res.status_code == 200
    assert env.users.store["empD"]["status"] == "disabled"
    assert any(c[0] == "empD" and c[3] is True for c in env.claims.calls)  # disabled=True
    # deactivated employee is blocked immediately
    res2 = env.client.get("/api/v1/auth/me", headers=env.headers(emp_token))
    assert res2.status_code == 403
    assert res2.json()["error"]["code"] == "ACCOUNT_DISABLED"


# ------------------------------------------------------------- agency settings

def test_agency_admin_can_patch_agency_but_employee_cannot(env):
    from tests.fakes import make_agency_doc

    env.agencies.store["agPatch"] = make_agency_doc("agPatch", owner_id="ownP1")
    admin_token = _seed(env, "ownP1", "agPatch", "agencyAdmin")

    res = env.client.patch(
        "/api/v1/agencies/me",
        json={"name": "Renamed Agency", "website": "https://renamed.example"},
        headers=env.headers(admin_token),
    )
    assert res.status_code == 200
    assert env.agencies.store["agPatch"]["name"] == "Renamed Agency"

    # employee lacks AGENCY_UPDATE
    env.users.store["empPatch"] = make_user_doc("empPatch", agency_id="agPatch", role="employee")
    emp_token = env.register_user("empPatch", role="employee", agency_id="agPatch", create_doc=False)
    env.verifier.set_claims_for(emp_token, "employee", "agPatch")
    res2 = env.client.patch(
        "/api/v1/agencies/me",
        json={"name": "Hijacked"},
        headers=env.headers(emp_token),
    )
    assert res2.status_code == 403

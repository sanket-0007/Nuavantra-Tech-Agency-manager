"""Agency settings (§17.4): profile + logo, custom statuses, session info,
notification prefs — plus the settings:write gate on agency updates."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid, **extra):
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid, **extra)
    return token, uid


# ------------------------------------------------------------- custom statuses


def test_owner_sets_custom_statuses_roundtrip(env):
    token, aid = _admin(env)
    h = env.headers(token)

    res = env.client.patch(
        "/api/v1/agencies/me",
        json={"customStatuses": ["Lead", "Onboarding", "Retainer"]},
        headers=h,
    )
    assert res.status_code == 200, res.text
    assert res.json()["customStatuses"] == ["Lead", "Onboarding", "Retainer"]

    got = env.client.get("/api/v1/agencies/me", headers=h).json()
    assert got["customStatuses"] == ["Lead", "Onboarding", "Retainer"]

    # audit trail records the change
    actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
    assert "agency.updated" in actions


def test_custom_status_validation(env):
    token, _aid = _admin(env)
    h = env.headers(token)

    # empty entry rejected
    res = env.client.patch("/api/v1/agencies/me", json={"customStatuses": ["Lead", " "]}, headers=h)
    assert res.status_code == 422
    # over 32 chars rejected
    res = env.client.patch(
        "/api/v1/agencies/me", json={"customStatuses": ["x" * 33]}, headers=h
    )
    assert res.status_code == 422
    # duplicates rejected (after trim)
    res = env.client.patch(
        "/api/v1/agencies/me", json={"customStatuses": ["Lead", " lead "]}, headers=h
    )
    assert res.status_code == 422
    # more than 10 rejected by the schema
    res = env.client.patch(
        "/api/v1/agencies/me", json={"customStatuses": [f"s{i}" for i in range(11)]}, headers=h
    )
    assert res.status_code == 422
    # non-list rejected
    res = env.client.patch("/api/v1/agencies/me", json={"customStatuses": "Lead"}, headers=h)
    assert res.status_code == 422

    # none of the bad writes changed anything
    got = env.client.get("/api/v1/agencies/me", headers=h).json()
    assert got["customStatuses"] == []


def test_clearing_custom_statuses(env):
    token, _aid = _admin(env)
    h = env.headers(token)
    env.client.patch("/api/v1/agencies/me", json={"customStatuses": ["Lead"]}, headers=h)
    res = env.client.patch("/api/v1/agencies/me", json={"customStatuses": []}, headers=h)
    assert res.status_code == 200
    assert res.json()["customStatuses"] == []


# ------------------------------------------------------------------- the gate


def test_agency_patch_requires_settings_write(env):
    """settings:write gates profile/logo/status updates (§17.4)."""
    token, aid = _admin(env)
    h = env.headers(token)

    # plain employee → 403
    emp_token, _uid = _employee(env, aid)
    res = env.client.patch(
        "/api/v1/agencies/me", json={"name": "Hacked Inc"}, headers=env.headers(emp_token)
    )
    assert res.status_code == 403

    # employee WITH agency:update override but without settings:write → still 403:
    # proves the route is gated by settings:write, not agency:update
    emp2_token, _uid2 = _employee(env, aid, permissions={"agency:update": True})
    res2 = env.client.patch(
        "/api/v1/agencies/me", json={"name": "Hacked Inc"}, headers=env.headers(emp2_token)
    )
    assert res2.status_code == 403

    # owner keeps full access (agencyAdmin holds settings:write)
    res3 = env.client.patch(
        "/api/v1/agencies/me",
        json={"name": "Renamed Agency", "logoUrl": "https://x.example/logo.png"},
        headers=h,
    )
    assert res3.status_code == 200, res3.text
    assert res3.json()["name"] == "Renamed Agency"
    assert res3.json()["logoUrl"] == "https://x.example/logo.png"


# -------------------------------------------------------------- session info


def test_session_info(env):
    token, aid = _admin(env)
    env.client.post("/api/v1/auth/logout-event", json={}, headers=env.headers(token))

    res = env.client.get("/api/v1/auth/session", headers=env.headers(token))
    assert res.status_code == 200
    body = res.json()
    assert body["role"] == "agencyAdmin"
    assert body["agencyId"] == aid
    assert body["mfaEnabled"] is False
    assert "settings:write" in body["permissions"]
    assert body["uid"]
    # timestamps serialize (logout was just recorded)
    assert body["lastLogoutAt"] is not None


def test_session_info_requires_auth(env):
    assert env.client.get("/api/v1/auth/session").status_code == 401


# ------------------------------------------------------- notification prefs


def test_notification_prefs_defaults_roundtrip(env):
    token, aid = _admin(env)
    h = env.headers(token)

    defaults = env.client.get("/api/v1/auth/notification-prefs", headers=h).json()
    assert defaults == {
        "dailyReportReminders": True,
        "approvalRequests": True,
        "taskAssignments": True,
        "overdueAlerts": True,
        "weeklySummary": True,
    }

    # turn two off
    payload = {**defaults, "weeklySummary": False, "overdueAlerts": False}
    res = env.client.put("/api/v1/auth/notification-prefs", json=payload, headers=h)
    assert res.status_code == 200, res.text
    assert res.json()["weeklySummary"] is False

    got = env.client.get("/api/v1/auth/notification-prefs", headers=h).json()
    assert got["weeklySummary"] is False
    assert got["overdueAlerts"] is False
    assert got["dailyReportReminders"] is True

    # another member of the same agency keeps their own switches
    emp_token, _uid = _employee(env, aid)
    emp_prefs = env.client.get(
        "/api/v1/auth/notification-prefs", headers=env.headers(emp_token)
    ).json()
    assert emp_prefs["weeklySummary"] is True


def test_notification_prefs_validation(env):
    token, _aid = _admin(env)
    h = env.headers(token)
    # unknown field rejected (strict model)
    res = env.client.put(
        "/api/v1/auth/notification-prefs", json={"nope": False}, headers=h
    )
    assert res.status_code == 422
    # non-coercible value rejected (pydantic accepts true/false/yes/no/1/0)
    res = env.client.put(
        "/api/v1/auth/notification-prefs", json={"weeklySummary": "maybe"}, headers=h
    )
    assert res.status_code == 422
    # anonymous rejected
    assert env.client.get("/api/v1/auth/notification-prefs").status_code == 401

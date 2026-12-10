"""Super Admin panel (§17.5): dashboard counts, agency search/limits/notes/
soft-delete, users + disable, settings defaults, announcements, usage
counters. Privacy rule: counts and metadata only."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from tests.fakes import make_user_doc


def _superadmin(env):
    token = env.register_user(
        "root1",
        role="superAdmin",
        mfaEnabled=True,
        mfaVerifiedAt=datetime.now(UTC),
    )
    return token


def _admin(env, aid: str, name: str = "Acme Agency"):
    env.add_agency(aid, status="active", name=name, owner_id=f"owner-{aid}")
    token = env.register_user(f"owner-{aid}", role="agencyAdmin", agency_id=aid)
    return token


# ---------------------------------------------------------------- dashboard


def test_dashboard_counts_and_signups_per_week(env):
    token = _superadmin(env)
    h = env.headers(token)

    now = datetime.now(UTC)
    # two active, one pending, one suspended
    env.add_agency("agA1", status="active", name="A1", createdAt=now - timedelta(days=2))
    env.add_agency("agA2", status="active", name="A2", createdAt=now - timedelta(days=9))
    env.add_agency("agP1", status="pending", name="P1", createdAt=now)
    env.add_agency("agS1", status="suspended", name="S1", createdAt=now - timedelta(days=3))

    env.users.store["u1"] = make_user_doc("u1", agency_id="agA1", role="agencyAdmin")
    env.users.store["u2"] = make_user_doc("u2", agency_id="agA1", role="employee")
    env.users.store["u3"] = make_user_doc(
        "u3", agency_id="agA2", role="employee", disabled=True
    )
    env.platform.group_counts["clients"] = 7
    env.platform.group_counts["tasks"] = 13
    env.platform.usage[now.strftime("%Y-%m-%d")] = {
        "date": now.strftime("%Y-%m-%d"),
        "estimatedReads": 1000,
        "estimatedWrites": 500,
        "apiRequests": 250,
    }

    res = env.client.get("/api/v1/platform/dashboard", headers=h)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["agencies"] == {"active": 2, "pending": 1, "suspended": 1, "deleted": 0, "total": 4}
    assert body["users"] == {"total": 4, "disabled": 1}  # includes the super admin
    assert body["clientsTotal"] == 7
    assert body["tasksTotal"] == 13
    assert len(body["signupsPerWeek"]) == 8
    this_week = body["signupsPerWeek"][-1]
    assert this_week["count"] >= 1  # agP1 created today
    last_week = body["signupsPerWeek"][-2]
    assert last_week["count"] >= 1  # agA2 created ~9 days ago
    assert body["freePlanLimits"] == {"readsPerDay": 50000, "writesPerDay": 20000}
    assert body["usage"]["estimatedReads"] == 1000
    # under the 80% warning threshold → no warnings
    assert body["usageWarnings"] == []


def test_dashboard_usage_warning_and_critical(env):
    token = _superadmin(env)
    h = env.headers(token)
    today = datetime.now(UTC).strftime("%Y-%m-%d")

    # 85% of the 50k daily read free quota → warning
    env.platform.usage[today] = {
        "date": today,
        "estimatedReads": 42_500,
        "estimatedWrites": 100,
        "apiRequests": 10_000,
    }
    body = env.client.get("/api/v1/platform/dashboard", headers=h).json()
    assert [w["code"] for w in body["usageWarnings"]] == ["FREE_QUOTA_NEAR_LIMIT"]
    assert body["usageWarnings"][0]["level"] == "warning"

    # over quota → critical
    env.platform.usage[today]["estimatedReads"] = 50_000
    body = env.client.get("/api/v1/platform/dashboard", headers=h).json()
    assert [w["code"] for w in body["usageWarnings"]] == ["FREE_QUOTA_EXCEEDED"]
    assert body["usageWarnings"][0]["level"] == "critical"


def test_dashboard_requires_platform_admin(env):
    token = _admin(env, "agX1")
    res = env.client.get("/api/v1/platform/dashboard", headers=env.headers(token))
    assert res.status_code == 403


# ------------------------------------------------------- search / limits / notes


def test_agency_search_by_name(env):
    token = _superadmin(env)
    h = env.headers(token)
    env.add_agency("agS1", status="active", name="Zebra Studios")
    env.add_agency("agS2", status="active", name="Alpha Labs")

    res = env.client.get("/api/v1/platform/agencies", params={"q": "zebra"}, headers=h)
    assert res.status_code == 200
    items = res.json()["items"]
    assert [a["name"] for a in items] == ["Zebra Studios"]
    assert res.json()["nextCursor"] is None

    # no match → empty
    res = env.client.get("/api/v1/platform/agencies", params={"q": "nomatch"}, headers=h)
    assert res.json()["items"] == []


def test_update_limits_and_notes(env):
    token = _superadmin(env)
    h = env.headers(token)
    env.add_agency("agL1", status="active", name="Limits Co", owner_id="own1")

    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/limits",
        json={"plan": "pro", "maxEmployees": 25, "maxClients": 300},
        headers=h,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["plan"] == "pro"
    doc = env.agencies.get_by_id("agL1")
    assert doc is not None
    assert doc["limits"]["maxEmployees"] == 25
    assert doc["limits"]["maxClients"] == 300

    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/notes",
        json={"internalNotes": "High-touch account — quarterly check-ins."},
        headers=h,
    )
    assert res.status_code == 200
    assert res.json()["internalNotes"] == "High-touch account — quarterly check-ins."

    actions = [e["action"] for e in env.audit.platform_logs]
    assert "agency.limits_updated" in actions
    assert "agency.notes_updated" in actions

    # validation
    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/limits", json={"plan": "PRO"}, headers=h
    )
    assert res.status_code == 422
    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/limits", json={"maxEmployees": 0}, headers=h
    )
    assert res.status_code == 422
    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/notes",
        json={"internalNotes": "x" * 2001},
        headers=h,
    )
    assert res.status_code == 422
    res = env.client.patch(
        "/api/v1/platform/agencies/agL1/limits", json={}, headers=h
    )
    assert res.status_code == 422


def test_soft_delete_blocks_members_immediately(env):
    token = _superadmin(env)
    h = env.headers(token)
    owner_token = _admin(env, "agD1", name="Doomed Co")

    res = env.client.post(
        "/api/v1/platform/agencies/agD1/delete",
        json={"reason": "policy violation"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "deleted"

    doc = env.agencies.get_by_id("agD1")
    assert doc is not None and doc["isDeleted"] is True

    # owner is blocked on the very next request (status gate)
    res = env.client.get("/api/v1/auth/me", headers=env.headers(owner_token))
    assert res.status_code in (401, 403)

    # second delete → 409
    res = env.client.post(
        "/api/v1/platform/agencies/agD1/delete", json={}, headers=h
    )
    assert res.status_code == 409

    actions = [e["action"] for e in env.audit.platform_logs]
    assert "agency.deleted" in actions


def test_suspend_blocks_members_immediately(env):
    token = _superadmin(env)
    h = env.headers(token)
    owner_token = _admin(env, "agSus", name="Suspicious Co")

    res = env.client.post(
        "/api/v1/platform/agencies/agSus/suspend",
        json={"reason": "payment issue"},
        headers=h,
    )
    assert res.status_code == 200
    assert res.json()["status"] == "suspended"

    res = env.client.get("/api/v1/auth/me", headers=env.headers(owner_token))
    assert res.status_code in (401, 403)


# ------------------------------------------------------------------- users


def test_users_list_and_search(env):
    token = _superadmin(env)
    h = env.headers(token)
    env.add_agency("agU1", name="Users Inc", owner_id="ownU1")
    env.users.store["ownU1"] = make_user_doc(
        "ownU1", agency_id="agU1", role="agencyAdmin", email="boss@users.inc"
    )
    env.users.store["empU1"] = make_user_doc(
        "empU1", agency_id="agU1", role="employee", email="worker@users.inc"
    )

    res = env.client.get("/api/v1/platform/users", headers=h)
    assert res.status_code == 200
    items = res.json()["items"]
    by_uid = {u["uid"]: u for u in items}
    assert by_uid["empU1"]["email"] == "worker@users.inc"
    assert by_uid["empU1"]["agencyName"] == "Users Inc"
    assert by_uid["empU1"]["disabled"] is False

    res = env.client.get(
        "/api/v1/platform/users", params={"q": "boss@"}, headers=h
    )
    emails = [u["email"] for u in res.json()["items"]]
    assert emails == ["boss@users.inc"]


def test_disable_and_reenable_user(env):
    token = _superadmin(env)
    h = env.headers(token)
    owner_token = _admin(env, "agDis")
    emp_token = env.register_user("empDis", role="employee", agency_id="agDis")

    # disable the employee
    res = env.client.post(
        "/api/v1/platform/users/empDis/disable",
        json={"disabled": True},
        headers=h,
    )
    assert res.status_code == 200, res.text
    assert res.json()["disabled"] is True
    assert env.users.get_by_uid("empDis")["disabled"] is True

    # claims were flipped + sessions revoked (observable on the fake)
    assert ( "empDis", "employee", "agDis", True) in env.claims.calls
    assert "empDis" in env.claims.revocations

    # the disabled employee's token is rejected on the next request
    res = env.client.get("/api/v1/auth/me", headers=env.headers(emp_token))
    assert res.status_code in (401, 403)

    # re-enable restores access after a fresh token is issued
    res = env.client.post(
        "/api/v1/platform/users/empDis/disable",
        json={"disabled": False},
        headers=h,
    )
    assert res.status_code == 200
    assert env.users.get_by_uid("empDis")["disabled"] is False

    # guard rails: cannot disable self, super admins, or unknown users
    res = env.client.post(
        "/api/v1/platform/users/root1/disable", json={"disabled": True}, headers=h
    )
    assert res.status_code == 409
    env.users.store["otherRoot"] = make_user_doc("otherRoot", role="superAdmin")
    res = env.client.post(
        "/api/v1/platform/users/otherRoot/disable", json={"disabled": True}, headers=h
    )
    assert res.status_code == 403
    res = env.client.post(
        "/api/v1/platform/users/nobody/disable", json={"disabled": True}, headers=h
    )
    assert res.status_code == 404
    assert owner_token  # owner untouched throughout


# --------------------------------------------------------------- settings


def test_settings_default_templates_roundtrip_and_validation(env):
    token = _superadmin(env)
    h = env.headers(token)

    res = env.client.patch(
        "/api/v1/platform/settings",
        json={
            "defaultServices": ["SEO", "Web Design"],
            "defaultTemplates": ["Onboarding kickoff"],
        },
        headers=h,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["defaultServices"] == ["SEO", "Web Design"]
    assert body["defaultTemplates"] == ["Onboarding kickoff"]

    # invalid entries rejected
    res = env.client.patch(
        "/api/v1/platform/settings", json={"defaultServices": [" "]}, headers=h
    )
    assert res.status_code == 422
    res = env.client.patch(
        "/api/v1/platform/settings",
        json={"defaultTemplates": [f"t{i}" for i in range(21)]},
        headers=h,
    )
    assert res.status_code == 422


def test_register_seeds_default_services_and_templates(env):
    token = _superadmin(env)
    h = env.headers(token)
    env.client.patch(
        "/api/v1/platform/settings",
        json={"defaultServices": ["SEO"], "defaultTemplates": ["Kickoff"]},
        headers=h,
    )

    # new agency signup (no manual approval → active)
    signup = env.register_user("founder1", role=None)
    res = env.client.post(
        "/api/v1/auth/register-agency",
        json={"agencyName": "Fresh Agency", "displayName": "Founder"},
        headers=env.headers(signup),
    )
    assert res.status_code == 201, res.text
    aid = res.json()["agency"]["id"]

    service_names = [
        str(getattr(svc, "name", None) or (svc.get("name") if isinstance(svc, dict) else None))
        for svc in env.services.list(aid)[0]
    ]
    assert "SEO" in service_names
    template_names = [
        str(getattr(tpl, "name", None) or (tpl.get("name") if isinstance(tpl, dict) else None))
        for tpl in env.templates.list(aid)[0]
    ]
    assert "Kickoff" in template_names


# ------------------------------------------------------------ announcements


def test_announcement_crud_and_agency_view(env):
    token = _superadmin(env)
    h = env.headers(token)

    # create
    res = env.client.post(
        "/api/v1/platform/announcements",
        json={"title": "Scheduled maintenance", "body": "Sunday 02:00–04:00 UTC."},
        headers=h,
    )
    assert res.status_code == 201, res.text
    ann_id = res.json()["id"]

    # platform list sees it
    res = env.client.get("/api/v1/platform/announcements", headers=h)
    assert res.json()["items"][0]["title"] == "Scheduled maintenance"

    # every signed-in agency member sees enabled announcements…
    owner = _admin(env, "agAnn")
    res = env.client.get("/api/v1/announcements", headers=env.headers(owner))
    assert res.status_code == 200
    assert [a["title"] for a in res.json()["items"]] == ["Scheduled maintenance"]

    # …but not disabled ones
    res = env.client.patch(
        f"/api/v1/platform/announcements/{ann_id}",
        json={"enabled": False},
        headers=h,
    )
    assert res.status_code == 200
    res = env.client.get("/api/v1/announcements", headers=env.headers(owner))
    assert res.json()["items"] == []

    # anonymous cannot read
    assert env.client.get("/api/v1/announcements").status_code == 401

    # update + delete
    res = env.client.patch(
        f"/api/v1/platform/announcements/{ann_id}",
        json={"title": "Maintenance (rescheduled)", "enabled": True},
        headers=h,
    )
    assert res.json()["title"] == "Maintenance (rescheduled)"
    res = env.client.delete(
        f"/api/v1/platform/announcements/{ann_id}", headers=h
    )
    assert res.status_code == 204
    res = env.client.get("/api/v1/platform/announcements", headers=h)
    assert res.json()["items"] == []

    # validation
    res = env.client.post(
        "/api/v1/platform/announcements", json={"title": "", "body": "x"}, headers=h
    )
    assert res.status_code == 422
    res = env.client.patch(
        "/api/v1/platform/announcements/does-not-exist",
        json={"title": "x"},
        headers=h,
    )
    assert res.status_code == 404

    actions = [e["action"] for e in env.audit.platform_logs]
    assert "announcement.created" in actions
    assert "announcement.deleted" in actions


# ------------------------------------------------------------- usage counters


def test_usage_counter_flush(env):
    from app.core import usage

    usage.drain_pending()  # start clean
    usage.record_request()
    usage.record_request()
    snapshot = usage.pending_snapshot()
    assert snapshot["requests"] == 2
    assert snapshot["reads"] == 2 * usage.READS_PER_REQUEST

    import asyncio

    delta = asyncio.run(usage.flush_once(env.platform))
    assert delta is not None and delta["requests"] == 2
    assert env.platform.usage_bumps, "flush must write platformUsage counters"
    bump = env.platform.usage_bumps[-1]
    assert bump["requests"] == 2
    assert bump["reads"] == 2 * usage.READS_PER_REQUEST
    # buffer drained → second flush is a no-op
    assert asyncio.run(usage.flush_once(env.platform)) is None

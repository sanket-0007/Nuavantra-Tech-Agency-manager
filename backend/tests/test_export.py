"""Data export & deletion request (§17.5): re-auth gate, rate limits,
auditing, tenant isolation, CSV injection protection, privacy export."""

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


def _client(env, h, name="Acme Co"):
    r = env.client.post("/api/v1/clients", json={"name": name, "status": "active"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _task(env, h, client_id, title="Ship page"):
    r = env.client.post(
        "/api/v1/tasks", json={"title": title, "clientId": client_id}, headers=h
    )
    assert r.status_code == 201, r.text
    return r.json()


# ------------------------------------------------------------ re-auth gate


def test_export_requires_recent_reauthentication(env):
    token, aid = _admin(env)
    h = env.headers(token)

    # credential older than 15 minutes → refused
    env.verifier.set_auth_time(token, 16 * 60)
    res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=h)
    assert res.status_code == 401
    assert res.json()["error"]["code"] == "REAUTH_REQUIRED"

    # no auth_time at all → refused (fail closed)
    env.verifier.set_auth_time(token, None)
    res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=h)
    assert res.status_code == 401

    # fresh credential → allowed
    env.verifier.set_auth_time(token, 60)
    res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=h)
    assert res.status_code == 200, res.text


def test_export_denied_for_employees(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    emp_token, _uid = _employee(env, aid)
    res = env.client.post(
        "/api/v1/export/agency", json={"format": "json"}, headers=env.headers(emp_token)
    )
    assert res.status_code == 403


# --------------------------------------------------------------- JSON export


def test_agency_export_json_shape_audit_and_isolation(env):
    token_a, aid_a = _admin(env)
    token_b, aid_b = _admin(env)
    ha, hb = env.headers(token_a), env.headers(token_b)

    client_a = _client(env, ha, "A Corp")
    _task(env, ha, client_a["id"], "A task")
    _client(env, hb, "B Corp")

    res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=ha)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["format"] == "json"
    assert body["filename"].endswith(".json")
    data = body["data"]
    assert data["agency"]["id"] == aid_a
    assert [c["name"] for c in data["clients"]] == ["A Corp"]
    assert any(t["title"] == "A task" for t in data["tasks"])
    for key in (
        "employees",
        "services",
        "taskTemplates",
        "metrics",
        "dailyReports",
        "timeEntries",
        "invoices",
        "monthlyReportPlans",
    ):
        assert key in data
    # agency B's client never leaks into A's export
    assert all(c["name"] != "B Corp" for c in data["clients"])

    # audited
    actions = [e["action"] for e in env.audit.activity_logs.get(aid_a, [])]
    assert "agency.exported" in actions


def test_agency_export_invalid_format(env):
    token, _aid = _admin(env)
    res = env.client.post(
        "/api/v1/export/agency", json={"format": "xml"}, headers=env.headers(token)
    )
    assert res.status_code == 422


def test_export_rate_limit(env):
    token, _aid = _admin(env)
    h = env.headers(token)
    for i in range(10):
        res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=h)
        assert res.status_code == 200, f"call {i}: {res.status_code}"
    res = env.client.post("/api/v1/export/agency", json={"format": "json"}, headers=h)
    assert res.status_code == 429


# ---------------------------------------------------------------- CSV export


def test_agency_export_csv_bundle_with_injection_protection(env):
    token, _aid = _admin(env)
    h = env.headers(token)
    _client(env, h, "=HYPERLINK(\"http://evil\",\"click\")")
    _client(env, h, "Normal Client")

    res = env.client.post("/api/v1/export/agency", json={"format": "csv"}, headers=h)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["format"] == "csv"
    names = [f["name"] for f in body["files"]]
    assert "agency.csv" in names
    assert "clients.csv" in names

    clients_csv = next(f["content"] for f in body["files"] if f["name"] == "clients.csv")
    assert "name" in clients_csv.splitlines()[0]
    # formula injection neutralised with a leading quote
    assert "'=HYPERLINK" in clients_csv
    assert "\n=HYPERLINK" not in clients_csv
    assert "Normal Client" in clients_csv


# --------------------------------------------------------- privacy self-export


def test_self_export_includes_own_data_only(env):
    token, aid = _admin(env)
    emp_token, emp_uid = _employee(env, aid)
    eh = env.headers(emp_token)

    # employee writes a daily report + time entry
    r = env.client.post(
        "/api/v1/daily-reports",
        json={"date": "2026-12-08", "content": "Shipped the landing page."},
        headers=eh,
    )
    assert r.status_code == 201, r.text
    r = env.client.post(
        "/api/v1/time-entries",
        json={"date": "2026-12-08", "hours": 2, "note": "deep work"},
        headers=eh,
    )
    assert r.status_code == 201, r.text

    res = env.client.post("/api/v1/export/self", json={}, headers=eh)
    assert res.status_code == 200, res.text
    body = res.json()
    data = body["data"]
    assert data["profile"]["id"] == emp_uid or data["profile"]["uid"] == emp_uid
    assert len(data["dailyReports"]) == 1
    assert len(data["timeEntries"]) == 1
    assert data["timeEntries"][0]["hours"] == 2
    assert "clients" not in data  # agency-wide lists stay in the agency export

    # audited in the agency trail
    actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
    assert "privacy.exported" in actions

    # also re-auth gated
    env.verifier.set_auth_time(emp_token, 20 * 60)
    res2 = env.client.post("/api/v1/export/self", json={}, headers=eh)
    assert res2.status_code == 401
    assert res2.json()["error"]["code"] == "REAUTH_REQUIRED"


# ------------------------------------------------------- deletion request flow


def test_deletion_request_flow(env):
    token, aid = _admin(env)
    h = env.headers(token)

    # wrong confirmation phrase → 422, nothing recorded
    res = env.client.post(
        "/api/v1/agencies/me/deletion-request", json={"confirmName": "wrong"}, headers=h
    )
    assert res.status_code == 422
    doc = env.agencies.get_by_id(aid)
    assert doc is not None and not doc.get("deletionRequestedAt")

    # correct phrase → pending request + audit
    name = env.agencies.get_by_id(aid)["name"]
    res = env.client.post(
        "/api/v1/agencies/me/deletion-request", json={"confirmName": name}, headers=h
    )
    assert res.status_code == 201, res.text
    assert res.json()["status"] == "pending"
    doc = env.agencies.get_by_id(aid)
    assert doc is not None and doc.get("deletionRequestedAt") is not None

    # surfaced on the agency summary (settings page shows it)
    summary = env.client.get("/api/v1/agencies/me", headers=h).json()
    assert summary["deletionRequestedAt"] is not None

    # duplicate request → 409
    res = env.client.post(
        "/api/v1/agencies/me/deletion-request", json={"confirmName": name}, headers=h
    )
    assert res.status_code == 409

    # cancel clears it
    res = env.client.delete("/api/v1/agencies/me/deletion-request", headers=h)
    assert res.status_code == 200
    doc = env.agencies.get_by_id(aid)
    assert doc is not None and not doc.get("deletionRequestedAt")
    actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
    assert "agency.deletion_requested" in actions
    assert "agency.deletion_request_cancelled" in actions


def test_deletion_request_gates(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    emp_token, _uid = _employee(env, aid)
    res = env.client.post(
        "/api/v1/agencies/me/deletion-request",
        json={"confirmName": "x"},
        headers=env.headers(emp_token),
    )
    assert res.status_code == 403  # no settings:write

    # cancel with nothing pending → 404
    token, _aid = _admin(env)
    res = env.client.delete(
        "/api/v1/agencies/me/deletion-request", headers=env.headers(token)
    )
    assert res.status_code == 404


def test_deletion_request_rate_limit(env):
    token, aid = _admin(env)
    h = env.headers(token)
    name = env.agencies.get_by_id(aid)["name"]
    for i in range(3):
        res = env.client.post(
            "/api/v1/agencies/me/deletion-request", json={"confirmName": name}, headers=h
        )
        assert res.status_code == 201, f"call {i}: {res.status_code}"
        # cancel so the 409 doesn't mask the rate limiter
        assert env.client.delete("/api/v1/agencies/me/deletion-request", headers=h).status_code == 200
    res = env.client.post(
        "/api/v1/agencies/me/deletion-request", json={"confirmName": name}, headers=h
    )
    assert res.status_code == 429


# ------------------------------------------------- task comments + presence


def test_agency_export_includes_task_comments_and_presence(env):
    token, aid = _admin(env)
    h = env.headers(token)
    client = _client(env, h)
    task = _task(env, h, client["id"])

    res = env.client.post(
        f"/api/v1/tasks/{task['id']}/comments",
        json={"body": "Design ready for review"},
        headers=h,
    )
    assert res.status_code == 201, res.text

    env.presence.set_status(aid, "owner-x", status="working", display_name="Owner")

    env.verifier.set_auth_time(token, 60)
    res = env.client.post(
        "/api/v1/export/agency", json={"format": "json"}, headers=h
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]

    comments = data.get("taskComments")
    assert comments, "task comments are part of the export"
    assert comments[0]["taskId"] == task["id"]
    assert comments[0]["body"] == "Design ready for review"
    assert "authorUid" in comments[0]

    presence = data.get("presence")
    assert presence, "presence snapshots are part of the export"
    assert any(p.get("uid") == "owner-x" for p in presence)


def test_self_export_includes_assigned_task_comments_and_own_presence(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    admin_token, _ = _admin_owner_in(env, aid)
    h = env.headers(admin_token)
    client = _client(env, h)
    task = _task(env, h, client["id"])

    emp_token, emp_uid = _employee(env, aid)
    # assign the task to the employee
    res = env.client.post(
        f"/api/v1/tasks/{task['id']}/assign",
        json={"assigneeUid": emp_uid},
        headers=h,
    )
    assert res.status_code == 200, res.text
    res = env.client.post(
        f"/api/v1/tasks/{task['id']}/comments",
        json={"body": "Picked this up"},
        headers=env.headers(emp_token),
    )
    assert res.status_code == 201, res.text
    env.presence.set_status(aid, emp_uid, status="working")

    env.verifier.set_auth_time(emp_token, 60)
    res = env.client.post(
        "/api/v1/export/self", json={"format": "json"}, headers=env.headers(emp_token)
    )
    assert res.status_code == 200, res.text
    data = res.json()["data"]
    assert data["assignedTasks"], "own assigned tasks included"
    assert data["taskComments"], "comments on own tasks included"
    assert data["taskComments"][0]["body"] == "Picked this up"
    assert data["presence"] and data["presence"]["uid"] == emp_uid


def _admin_owner_in(env, aid):
    """Register an owner inside an existing agency."""
    uid = f"own-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="agencyAdmin", agency_id=aid)
    env.agencies.update(aid, {"ownerId": uid})
    return token, uid

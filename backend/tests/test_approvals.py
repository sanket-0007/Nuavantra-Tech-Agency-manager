"""Approvals API — logging, response, auto-advance, reminders, RBAC, isolation."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    return env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)


def _log(env, token, **extra):
    body = {"title": "Homepage design v2", "clientId": "client-1", "channel": "email"}
    body.update(extra)
    return env.client.post("/api/v1/approvals", json=body, headers=env.headers(token))


class TestApprovals:
    def test_log_list_and_days_waiting(self, env):
        token, _ = _admin(env)
        created = _log(env, token)
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["response"] == "pending"
        assert body["daysWaiting"] >= 0

        listed = env.client.get("/api/v1/approvals", headers=env.headers(token)).json()
        assert [a["id"] for a in listed["items"]] == [body["id"]]

        pending = env.client.get("/api/v1/approvals?response=pending", headers=env.headers(token))
        assert len(pending.json()["items"]) == 1
        # invalid filter → 422
        bad = env.client.get("/api/v1/approvals?response=bogus", headers=env.headers(token))
        assert bad.status_code == 422

    def test_invalid_channel_rejected(self, env):
        token, _ = _admin(env)
        r = _log(env, token, channel="carrier-pigeon")
        assert r.status_code == 422

    def test_respond_approved_moves_task_and_notifies_assignee(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        h = env.headers(admin)
        # employee uid from roster
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")

        task = env.client.post(
            "/api/v1/tasks", json={"title": "Client work", "assigneeUid": emp_uid}, headers=h
        ).json()
        approval = _log(env, admin, taskId=task["id"]).json()

        responded = env.client.patch(
            f"/api/v1/approvals/{approval['id']}",
            json={"response": "approved", "feedback": "Looks great!"},
            headers=h,
        )
        assert responded.status_code == 200, responded.text
        body = responded.json()
        assert body["response"] == "approved"
        assert body["turnaroundDays"] is not None
        assert body["taskMovedTo"] == "approved_ready"

        moved = env.client.get(f"/api/v1/tasks/{task['id']}", headers=h).json()
        assert moved["statusKey"] == "approved_ready"

        # assignee got the notification
        inbox = env.client.get("/api/v1/notifications", headers=env.headers(emp)).json()
        assert any(n["type"] == "approval.approved" for n in inbox["items"])

        # second response → 409
        again = env.client.patch(
            f"/api/v1/approvals/{approval['id']}",
            json={"response": "approved"}, headers=h,
        )
        assert again.status_code == 409

    def test_changes_requested_does_not_move_task(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        task = env.client.post("/api/v1/tasks", json={"title": "T"}, headers=h).json()
        approval = _log(env, token, taskId=task["id"]).json()
        r = env.client.patch(
            f"/api/v1/approvals/{approval['id']}",
            json={"response": "changes_requested", "feedback": "darker"},
            headers=h,
        )
        assert r.status_code == 200
        assert r.json()["taskMovedTo"] is None
        assert env.client.get(f"/api/v1/tasks/{task['id']}", headers=h).json()["statusKey"] == "todo"

    def test_reminder_message_uses_client_name(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        env.client.post("/api/v1/clients", json={"name": "Acme Co"}, headers=h)
        client_id = env.client.get("/api/v1/clients", headers=h).json()["items"][0]["id"]
        approval = _log(env, token, clientId=client_id).json()
        r = env.client.get(f"/api/v1/approvals/{approval['id']}/reminder", headers=h)
        assert r.status_code == 200
        msg = r.json()["message"]
        assert "Acme Co" in msg
        assert "Homepage design v2" in msg

    def test_stats_aggregates(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        a1 = _log(env, token).json()
        _log(env, token, title="Second")
        env.client.patch(
            f"/api/v1/approvals/{a1['id']}", json={"response": "approved"}, headers=h
        )
        stats = env.client.get("/api/v1/approvals/stats", headers=h).json()
        assert stats["total"] == 2
        assert stats["byResponse"]["approved"] == 1
        assert stats["pendingCount"] == 1
        assert stats["avgTurnaroundDays"] is not None

    def test_employee_cannot_read_or_write_approvals_by_default(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        _log(env, admin)
        # read denied (approvals:read is owner-only by default)
        assert env.client.get("/api/v1/approvals", headers=env.headers(emp)).status_code == 403
        # write denied
        assert _log(env, emp).status_code == 403

    def test_employee_with_granted_permission_can_read(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        _log(env, admin)
        roster = env.client.get("/api/v1/employees", headers=env.headers(admin)).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        env.client.patch(
            f"/api/v1/employees/{emp_uid}",
            json={"permissions": {"approvals:read": True}},
            headers=env.headers(admin),
        )
        assert env.client.get("/api/v1/approvals", headers=env.headers(emp)).status_code == 200
        # …but write still denied
        assert _log(env, emp).status_code == 403

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        approval = _log(env, token_a).json()
        assert env.client.get(
            f"/api/v1/approvals/{approval['id']}", headers=env.headers(token_b)
        ).status_code == 404
        assert env.client.patch(
            f"/api/v1/approvals/{approval['id']}",
            json={"response": "approved"}, headers=env.headers(token_b),
        ).status_code == 404
        assert env.client.delete(
            f"/api/v1/approvals/{approval['id']}", headers=env.headers(token_b)
        ).status_code == 404
        # stats are per-agency
        assert env.client.get("/api/v1/approvals/stats", headers=env.headers(token_b)).json()["total"] == 0

    def test_delete(self, env):
        token, _ = _admin(env)
        approval = _log(env, token).json()
        assert env.client.delete(
            f"/api/v1/approvals/{approval['id']}", headers=env.headers(token)
        ).status_code == 204
        assert env.client.get(
            f"/api/v1/approvals/{approval['id']}", headers=env.headers(token)
        ).status_code == 404

    def test_xss_feedback_roundtrips_as_text(self, env):
        """Stored verbatim as data — rendered as text by React, never executed."""
        token, _ = _admin(env)
        approval = _log(env, token).json()
        payload = '<script>alert("xss")</script><img src=x onerror=alert(1)>'
        r = env.client.patch(
            f"/api/v1/approvals/{approval['id']}",
            json={"response": "changes_requested", "feedback": payload},
            headers=env.headers(token),
        )
        assert r.status_code == 200
        # round-trips byte-for-byte as TEXT (no server-side interpretation)
        assert r.json()["feedback"] == payload

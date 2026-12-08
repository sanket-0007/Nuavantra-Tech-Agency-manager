"""Presence + notifications APIs (Phase 2 batch F)."""

from __future__ import annotations

import uuid


def _setup(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    admin = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    emp = env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)
    return admin, emp, aid


class TestPresence:
    def test_employee_sets_own_presence_and_admin_reads_board(self, env):
        admin, emp, _ = _setup(env)
        r = env.client.post(
            "/api/v1/presence",
            json={"status": "working", "taskId": "t-1"},
            headers=env.headers(emp),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "working"
        assert body["staleAfterSeconds"] == 150

        env.client.post("/api/v1/presence", json={"status": "paused"}, headers=env.headers(admin))

        board = env.client.get("/api/v1/presence", headers=env.headers(admin))
        assert board.status_code == 200
        statuses = {i["uid"]: i["status"] for i in board.json()["items"]}
        assert "paused" in statuses.values()
        assert "working" in statuses.values()

    def test_employee_cannot_read_full_board_without_presence_read(self, env):
        # employees don't hold presence:read by default
        _, emp, _ = _setup(env)
        r = env.client.get("/api/v1/presence", headers=env.headers(emp))
        assert r.status_code == 403

    def test_invalid_status_rejected(self, env):
        _, emp, _ = _setup(env)
        r = env.client.post("/api/v1/presence", json={"status": "flying"}, headers=env.headers(emp))
        assert r.status_code == 422

    def test_presence_is_tenant_scoped(self, env):
        admin_a, _, _ = _setup(env)
        admin_b, _, _ = _setup(env)
        env.client.post("/api/v1/presence", json={"status": "working"}, headers=env.headers(admin_a))
        board_b = env.client.get("/api/v1/presence", headers=env.headers(admin_b)).json()
        assert board_b["items"] == []


class TestNotifications:
    def test_assign_creates_notification_for_assignee(self, env):
        admin, emp, _ = _setup(env)
        roster = env.client.get("/api/v1/employees", headers=env.headers(admin)).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        tid = env.client.post("/api/v1/tasks", json={"title": "Notify me"}, headers=env.headers(admin)).json()["id"]
        env.client.post(
            f"/api/v1/tasks/{tid}/assign", json={"assigneeUid": emp_uid}, headers=env.headers(admin)
        )

        inbox = env.client.get("/api/v1/notifications", headers=env.headers(emp))
        assert inbox.status_code == 200
        items = inbox.json()["items"]
        assert inbox.json()["unread"] == 1
        assert any(i["type"] == "task.assigned" and "Notify me" in i["title"] for i in items)

        # admin's inbox stays empty
        assert env.client.get("/api/v1/notifications", headers=env.headers(admin)).json()["items"] == []

    def test_comment_notifies_assignee_but_not_author(self, env):
        admin, emp, _ = _setup(env)
        roster = env.client.get("/api/v1/employees", headers=env.headers(admin)).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        tid = env.client.post("/api/v1/tasks", json={"title": "Discuss"}, headers=env.headers(admin)).json()["id"]
        env.client.post(f"/api/v1/tasks/{tid}/assign", json={"assigneeUid": emp_uid}, headers=env.headers(admin))
        # clear the assignment notification so we can count precisely
        env.client.post("/api/v1/notifications/read-all", headers=env.headers(emp))

        # assignee comments → admin (task creator) gets notified? assignee IS emp; comment by emp
        # → no notification to self; admin is not assignee → none either
        env.client.post(
            f"/api/v1/tasks/{tid}/comments", json={"body": "on it"}, headers=env.headers(emp)
        )
        assert env.client.get("/api/v1/notifications", headers=env.headers(emp)).json()["unread"] == 0

        # admin comments → assignee notified
        env.client.post(
            f"/api/v1/tasks/{tid}/comments", json={"body": "needs changes"}, headers=env.headers(admin)
        )
        emp_inbox = env.client.get("/api/v1/notifications", headers=env.headers(emp)).json()
        assert emp_inbox["unread"] == 1
        assert emp_inbox["items"][0]["type"] == "task.commented"

    def test_mark_read_and_read_all(self, env):
        admin, emp, _ = _setup(env)
        roster = env.client.get("/api/v1/employees", headers=env.headers(admin)).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        tid = env.client.post("/api/v1/tasks", json={"title": "A"}, headers=env.headers(admin)).json()["id"]
        env.client.post(f"/api/v1/tasks/{tid}/assign", json={"assigneeUid": emp_uid}, headers=env.headers(admin))

        inbox = env.client.get("/api/v1/notifications", headers=env.headers(emp)).json()
        nid = inbox["items"][0]["id"]
        one = env.client.post(f"/api/v1/notifications/{nid}/read", headers=env.headers(emp)).json()
        assert one["read"] is True and one["unread"] == 0

        # create another
        tid2 = env.client.post("/api/v1/tasks", json={"title": "B"}, headers=env.headers(admin)).json()["id"]
        env.client.post(f"/api/v1/tasks/{tid2}/assign", json={"assigneeUid": emp_uid}, headers=env.headers(admin))
        all_read = env.client.post("/api/v1/notifications/read-all", headers=env.headers(emp)).json()
        assert all_read["marked"] == 1 and all_read["unread"] == 0

    def test_cannot_mark_someone_elses_notification(self, env):
        admin, emp, _ = _setup(env)
        roster = env.client.get("/api/v1/employees", headers=env.headers(admin)).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        tid = env.client.post("/api/v1/tasks", json={"title": "Private"}, headers=env.headers(admin)).json()["id"]
        env.client.post(f"/api/v1/tasks/{tid}/assign", json={"assigneeUid": emp_uid}, headers=env.headers(admin))
        nid = env.client.get("/api/v1/notifications", headers=env.headers(emp)).json()["items"][0]["id"]
        # admin tries to read the EMPLOYEE's notification → 404 (not theirs)
        r = env.client.post(f"/api/v1/notifications/{nid}/read", headers=env.headers(admin))
        assert r.status_code == 404
        # unread list of admin does not contain it either
        assert env.client.get("/api/v1/notifications", headers=env.headers(admin)).json()["items"] == []

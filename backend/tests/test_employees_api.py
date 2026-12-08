"""Employee roster: workload + effective permissions (Phase 2 batch E)."""

from __future__ import annotations

import uuid


def _setup(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    admin = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    emp = env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)
    return admin, emp, aid


class TestEmployeeRoster:
    def test_list_includes_workload_and_effective_permissions(self, env):
        admin, emp, _ = _setup(env)
        h = env.headers(admin)

        # assign two open tasks to the employee
        emp_uid = None
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        for title in ("One", "Two"):
            created = env.client.post(
                "/api/v1/tasks", json={"title": title}, headers=h
            )
            assert created.status_code == 201
            env.client.post(
                f"/api/v1/tasks/{created.json()['id']}/assign",
                json={"assigneeUid": emp_uid},
                headers=h,
            )

        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        entry = next(u for u in roster if u["uid"] == emp_uid)
        assert entry["activeTasks"] == 2
        assert "tasks:write" in entry["effectivePermissions"]
        assert "clients:write" not in entry["effectivePermissions"]  # owner-only by default
        assert "platform:manage" not in entry["effectivePermissions"]

    def test_permission_overrides_change_effective_permissions(self, env):
        admin, _, _ = _setup(env)
        h = env.headers(admin)
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp = next(u for u in roster if u["role"] == "employee")
        assert "clients:write" not in emp["effectivePermissions"]

        patched = env.client.patch(
            f"/api/v1/employees/{emp['uid']}",
            json={"permissions": {"clients:write": True}},
            headers=h,
        )
        assert patched.status_code == 200
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp = next(u for u in roster if u["uid"] == emp["uid"])
        assert "clients:write" in emp["effectivePermissions"]
        assert emp["permissions"]["clients:write"] is True

        # revoking a default permission removes it
        env.client.patch(
            f"/api/v1/employees/{emp['uid']}",
            json={"permissions": {"tasks:write": False}},
            headers=h,
        )
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp = next(u for u in roster if u["uid"] == emp["uid"])
        assert "tasks:write" not in emp["effectivePermissions"]
        # platform:manage can never be granted to an employee
        env.client.patch(
            f"/api/v1/employees/{emp['uid']}",
            json={"permissions": {"platform:manage": True}},
            headers=h,
        )
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp = next(u for u in roster if u["uid"] == emp["uid"])
        assert "platform:manage" not in emp["effectivePermissions"]

    def test_completed_tasks_leave_the_workload(self, env):
        admin, _, _ = _setup(env)
        h = env.headers(admin)
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp = next(u for u in roster if u["role"] == "employee")
        tid = env.client.post("/api/v1/tasks", json={"title": "Done soon"}, headers=h).json()["id"]
        env.client.post(f"/api/v1/tasks/{tid}/assign", json={"assigneeUid": emp["uid"]}, headers=h)
        env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        roster = env.client.get("/api/v1/employees", headers=h).json()["items"]
        entry = next(u for u in roster if u["uid"] == emp["uid"])
        assert entry["activeTasks"] == 0

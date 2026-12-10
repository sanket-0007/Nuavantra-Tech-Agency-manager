"""Owner overview dashboard API — real aggregates, alerts, rebuild, isolation.

Unit tests run against the in-memory fakes (FakeStatsRepository keeps the
production reconcile math); emulator integration tests prove the same flows
against real Firestore (see tests/integration/test_repositories_emulator.py).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime


def _today() -> str:
    """Current UTC date — the overview computes alerts against `now`."""
    return datetime.now(UTC).date().isoformat()


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    """Returns (token, uid) so tests can use both correctly."""
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid)
    return token, uid


def _create_client(env, h, name="Acme Co"):
    r = env.client.post("/api/v1/clients", json={"name": name, "status": "active"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _create_task(env, h, **overrides):
    payload = {"title": "Ship landing page", **overrides}
    r = env.client.post("/api/v1/tasks", json=payload, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


class TestOverviewAccess:
    def test_owner_gets_full_shape(self, env):
        token, _ = _admin(env)
        r = env.client.get("/api/v1/stats/overview", headers=env.headers(token))
        assert r.status_code == 200, r.text
        body = r.json()
        for key in ("cards", "charts", "alerts", "teamBoard", "generatedAt", "statsUpdatedAt"):
            assert key in body, f"missing {key}"
        for key in ("totalClients", "activeClients", "totalTasks", "tasksInProgress",
                    "completedThisWeek", "spendThisMonth", "hoursThisMonth",
                    "overdueTasks", "awaitingApproval", "employeesWorkingNow"):
            assert key in body["cards"], f"missing card {key}"
        for key in ("tasksByStatus", "workload", "clientProgress", "monthly", "approvals"):
            assert key in body["charts"], f"missing chart {key}"
        for key in ("overdueTasks", "staleApprovals", "idleEmployees",
                    "inactiveClients", "missingReports"):
            assert key in body["alerts"], f"missing alert {key}"

    def test_employee_forbidden(self, env):
        token, aid = _admin(env)
        emp_token, _ = _employee(env, aid)
        r = env.client.get("/api/v1/stats/overview", headers=env.headers(emp_token))
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_anonymous_unauthorized(self, env):
        _admin(env)
        r = env.client.get("/api/v1/stats/overview")
        assert r.status_code == 401


class TestOverviewAggregates:
    def test_cards_reflect_real_writes(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        client = _create_client(env, h)
        task = _create_task(env, h, clientId=client["id"])

        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["totalClients"] == 1
        assert body["cards"]["activeClients"] == 1
        assert body["cards"]["totalTasks"] == 1
        statuses = {s["key"]: s["count"] for s in body["charts"]["tasksByStatus"]}
        assert statuses.get("todo") == 1

        # move to in_progress → chart + tasksInProgress move
        moved = env.client.post(
            f"/api/v1/tasks/{task['id']}/move",
            json={"statusKey": "in_progress", "position": 0},
            headers=h,
        )
        assert moved.status_code == 200, moved.text
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["tasksInProgress"] == 1

        # complete it → completedThisWeek + done status + client progress
        done = env.client.patch(
            f"/api/v1/tasks/{task['id']}", json={"statusKey": "done"}, headers=h
        )
        assert done.status_code == 200, done.text
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["completedThisWeek"] == 1
        statuses = {s["key"]: s["count"] for s in body["charts"]["tasksByStatus"]}
        assert statuses.get("done") == 1
        progress = {p["clientId"]: p for p in body["charts"]["clientProgress"]}
        assert progress[client["id"]]["completed"] == 1
        assert progress[client["id"]]["total"] == 1

    def test_workload_tracks_assignment(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        _, emp = _employee(env, aid)
        client = _create_client(env, h)
        task = _create_task(env, h, clientId=client["id"])
        r = env.client.post(
            f"/api/v1/tasks/{task['id']}/assign",
            json={"assigneeUid": emp},
            headers=h,
        )
        assert r.status_code == 200, r.text
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        workload = {w["uid"]: w for w in body["charts"]["workload"]}
        assert workload[emp]["activeTasks"] == 1
        assert workload[emp]["name"]  # joined from the users collection

    def test_hours_this_month_from_time_entries(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        emp_token, _ = _employee(env, aid)
        eh = env.headers(emp_token)
        r = env.client.post(
            "/api/v1/time-entries",
            json={"date": _today(), "hours": 2.5, "note": "dashboard work"},
            headers=eh,
        )
        assert r.status_code == 201, r.text
        entry_id = r.json()["id"]

        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["hoursThisMonth"] == 2.5

        # deleting the entry folds the hours back out
        d = env.client.delete(f"/api/v1/time-entries/{entry_id}", headers=eh)
        assert d.status_code == 204
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["hoursThisMonth"] == 0.0

    def test_soft_deleted_task_leaves_totals(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        task = _create_task(env, h)
        r = env.client.delete(f"/api/v1/tasks/{task['id']}", headers=h)
        assert r.status_code == 204
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        assert body["cards"]["totalTasks"] == 0
        statuses = {s["key"]: s["count"] for s in body["charts"]["tasksByStatus"]}
        assert statuses.get("todo", 0) == 0


class TestOverviewAlerts:
    def test_overdue_task_alert(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        task = _create_task(env, h, dueDate="2020-01-01")
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        overdue_ids = [t["id"] for t in body["alerts"]["overdueTasks"]]
        assert task["id"] in overdue_ids
        assert body["cards"]["overdueTasks"] >= 1

        # completing it clears the alert (not overdue anymore)
        env.client.patch(f"/api/v1/tasks/{task['id']}", json={"statusKey": "done"}, headers=h)
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        overdue_ids = [t["id"] for t in body["alerts"]["overdueTasks"]]
        assert task["id"] not in overdue_ids

    def test_missing_daily_report_alert(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        emp_token, emp = _employee(env, aid)
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        missing = [m["uid"] for m in body["alerts"]["missingReports"]]
        assert emp in missing

        # filing today's report clears the alert
        r = env.client.post(
            "/api/v1/daily-reports",
            json={"date": _today(), "content": "Done."},
            headers=env.headers(emp_token),
        )
        assert r.status_code == 201, r.text
        body = env.client.get("/api/v1/stats/overview", headers=h).json()
        missing = [m["uid"] for m in body["alerts"]["missingReports"]]
        assert emp not in missing


class TestRebuild:
    def test_owner_rebuilds(self, env):
        token, aid = _admin(env)
        _create_client(env, env.headers(token))
        r = env.client.post("/api/v1/stats/rebuild", headers=env.headers(token))
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["ok"] is True
        assert body["cards"]["totalClients"] == 1
        assert aid in env.stats.rebuild_calls

    def test_employee_cannot_rebuild(self, env):
        token, aid = _admin(env)
        emp_token, _ = _employee(env, aid)
        r = env.client.post("/api/v1/stats/rebuild", headers=env.headers(emp_token))
        assert r.status_code == 403


class TestTenantIsolation:
    def test_agency_sees_only_its_own_stats(self, env):
        token_a, aid_a = _admin(env)
        token_b, aid_b = _admin(env)
        ha, hb = env.headers(token_a), env.headers(token_b)

        client = _create_client(env, ha, name="A Client")
        _create_task(env, ha, clientId=client["id"], dueDate="2020-01-01")
        env.client.post(
            "/api/v1/time-entries",
            json={"date": _today(), "hours": 4.0, "note": "A work"},
            headers=ha,
        )

        body_b = env.client.get("/api/v1/stats/overview", headers=hb).json()
        assert body_b["cards"]["totalClients"] == 0
        assert body_b["cards"]["totalTasks"] == 0
        assert body_b["cards"]["hoursThisMonth"] == 0.0
        assert body_b["alerts"]["overdueTasks"] == []
        assert body_b["charts"]["clientProgress"] == []

        body_a = env.client.get("/api/v1/stats/overview", headers=ha).json()
        assert body_a["cards"]["totalClients"] == 1
        assert body_a["cards"]["totalTasks"] == 1
        assert body_a["cards"]["hoursThisMonth"] == 4.0
        assert len(body_a["alerts"]["overdueTasks"]) == 1
        # B's rebuild never touches A's doc, and A's numbers survive it
        env.client.post("/api/v1/stats/rebuild", headers=hb)
        assert aid_a not in env.stats.rebuild_calls
        assert aid_b in env.stats.rebuild_calls
        body_a2 = env.client.get("/api/v1/stats/overview", headers=ha).json()
        assert body_a2["cards"]["totalClients"] == 1

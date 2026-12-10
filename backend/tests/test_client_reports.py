"""Monthly client report + weekly team summary — real assembled data (§17.6)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid)
    return token, uid


def _client(env, h, name="Acme Co"):
    r = env.client.post("/api/v1/clients", json={"name": name, "status": "active"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _month() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


class TestMonthlyReport:
    def test_sections_deliverables_and_plan(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        month = _month()
        today = _today()

        # two ad rows + one web row for this client this month
        for counters in (
            {"impressions": 1000, "clicks": 50, "spend": 25},
            {"impressions": 500, "clicks": 30, "spend": 15},
        ):
            r = env.client.post(
                "/api/v1/metrics",
                json={"clientId": client["id"], "platform": "meta_ads",
                      "date": today, "category": "ad", "counters": counters},
                headers=h,
            )
            assert r.status_code == 201, r.text
        r = env.client.post(
            "/api/v1/metrics",
            json={"clientId": client["id"], "platform": "ga4",
                  "date": today, "category": "web",
                  "counters": {"sessions": 400, "clicks": 120}},
            headers=h,
        )
        assert r.status_code == 201, r.text

        # a completed deliverable this month
        task = env.client.post(
            "/api/v1/tasks",
            json={"title": "Hero banner", "clientId": client["id"]},
            headers=h,
        ).json()
        done = env.client.patch(
            f"/api/v1/tasks/{task['id']}", json={"statusKey": "done"}, headers=h
        )
        assert done.status_code == 200, done.text

        body = env.client.get(
            f"/api/v1/reports/monthly?clientId={client['id']}&month={month}",
            headers=h,
        )
        assert body.status_code == 200, body.text
        report = body.json()
        assert report["clientName"] == "Acme Co"
        assert report["sections"]["ads"]["impressions"] == 1500
        assert report["sections"]["ads"]["spend"] == 40
        assert report["sections"]["website"]["sessions"] == 400
        assert report["sections"]["seo"]["impressions"] == 0
        assert report["sections"]["social"]["clicks"] == 0
        assert [d["title"] for d in report["deliverables"]] == ["Hero banner"]
        assert report["plan"] == ""

        # author the next-month plan, then read it back
        saved = env.client.patch(
            "/api/v1/reports/monthly/plan",
            json={"clientId": client["id"], "month": month,
                  "plan": "Launch Google Ads retargeting; ship blog refresh."},
            headers=h,
        )
        assert saved.status_code == 200, saved.text
        report2 = env.client.get(
            f"/api/v1/reports/monthly?clientId={client['id']}&month={month}",
            headers=h,
        ).json()
        assert "retargeting" in report2["plan"]

        actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
        assert "report.plan_saved" in actions

    def test_tenant_isolation_and_validation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        ha, hb = env.headers(token_a), env.headers(token_b)
        client_a = _client(env, ha, name="A Client")

        # agency B cannot read A's client report
        denied = env.client.get(
            f"/api/v1/reports/monthly?clientId={client_a['id']}", headers=hb
        )
        assert denied.status_code == 404

        # nor save a plan on A's client
        plan = env.client.patch(
            "/api/v1/reports/monthly/plan",
            json={"clientId": client_a["id"], "month": _month(), "plan": "hi"},
            headers=hb,
        )
        assert plan.status_code == 404

        # bad month format rejected
        bad = env.client.get(
            f"/api/v1/reports/monthly?clientId={client_a['id']}&month=2026-13",
            headers=ha,
        )
        assert bad.status_code == 422

        # plan longer than the cap rejected
        too_long = env.client.patch(
            "/api/v1/reports/monthly/plan",
            json={"clientId": client_a["id"], "month": _month(), "plan": "x" * 5001},
            headers=ha,
        )
        assert too_long.status_code == 422

    def test_employee_can_read_but_not_save_plan(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        emp_token, _ = _employee(env, aid)
        eh = env.headers(emp_token)

        read = env.client.get(
            f"/api/v1/reports/monthly?clientId={client['id']}", headers=eh
        )
        assert read.status_code == 200, read.text

        save = env.client.patch(
            "/api/v1/reports/monthly/plan",
            json={"clientId": client["id"], "month": _month(), "plan": "sneaky"},
            headers=eh,
        )
        assert save.status_code == 403


class TestWeeklySummary:
    def test_assembles_did_in_progress_pending_and_time(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        emp_token, emp = _employee(env, aid)
        eh = env.headers(emp_token)
        client = _client(env, h)

        # completed this week (done now → completedAt = today)
        t_done = env.client.post(
            "/api/v1/tasks",
            json={"title": "Shipped homepage", "clientId": client["id"],
                  "assigneeUid": emp},
            headers=h,
        ).json()
        env.client.patch(f"/api/v1/tasks/{t_done['id']}",
                         json={"statusKey": "done"}, headers=h)

        # in progress
        t_wip = env.client.post(
            "/api/v1/tasks",
            json={"title": "Landing copy", "clientId": client["id"],
                  "assigneeUid": emp, "priority": "high"},
            headers=h,
        ).json()
        env.client.post(f"/api/v1/tasks/{t_wip['id']}/move",
                        json={"statusKey": "in_progress", "position": 1}, headers=h)

        # overdue pending
        env.client.post(
            "/api/v1/tasks",
            json={"title": "Old logo", "clientId": client["id"],
                  "dueDate": "2020-01-01", "priority": "urgent"},
            headers=h,
        )

        # time logged this week by the employee
        logged = env.client.post(
            "/api/v1/time-entries",
            json={"date": _today(), "hours": 3, "note": "design", "clientId": client["id"]},
            headers=eh,
        )
        assert logged.status_code == 201, logged.text

        body = env.client.get("/api/v1/reports/weekly", headers=h)
        assert body.status_code == 200, body.text
        week = body.json()

        did_titles = [t["title"] for g in week["did"] for t in g["tasks"]]
        assert "Shipped homepage" in did_titles
        wip_titles = [t["title"] for g in week["inProgress"] for t in g["tasks"]]
        assert "Landing copy" in wip_titles
        pending_titles = [t["title"] for g in week["pending"] for t in g["tasks"]]
        assert "Old logo" in pending_titles
        overdue_titles = [t["title"] for t in week["overdue"]]
        assert "Old logo" in overdue_titles
        next_titles = [t["title"] for t in week["next"]]
        assert "Old logo" in next_titles  # urgent sorts first
        time_rows = {r["uid"]: r["hours"] for r in week["timeLogged"]}
        assert time_rows.get(emp) == 3
        # employee names joined from the users collection
        did_entry = next(g for g in week["did"] if g["tasks"])
        assert did_entry["name"]

    def test_weekly_is_scoped_and_employee_readable(self, env):
        token_a, aid_a = _admin(env)
        token_b, _ = _admin(env)
        ha, hb = env.headers(token_a), env.headers(token_b)
        client = _client(env, ha)
        secret = env.client.post(
            "/api/v1/tasks",
            json={"title": "Secret A task", "clientId": client["id"]},
            headers=ha,
        ).json()
        env.client.patch(
            f"/api/v1/tasks/{secret['id']}", json={"statusKey": "done"}, headers=ha
        )

        week_b = env.client.get("/api/v1/reports/weekly", headers=hb).json()
        titles_b = [t["title"] for g in week_b["did"] for t in g["tasks"]]
        titles_b += [t["title"] for g in week_b["pending"] for t in g["tasks"]]
        assert "Secret A task" not in titles_b

        # employee of A can read (reports:read is in the employee defaults)
        emp_token, _ = _employee(env, aid_a)
        read = env.client.get("/api/v1/reports/weekly", headers=env.headers(emp_token))
        assert read.status_code == 200
        week_a = read.json()
        titles_a = [t["title"] for g in week_a["did"] for t in g["tasks"]]
        titles_a += [t["title"] for g in week_a["pending"] for t in g["tasks"]]
        assert "Secret A task" in titles_a

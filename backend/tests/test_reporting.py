"""Daily reports + time entries — author scoping, owner review, isolation, XSS."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    return env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)


class TestDailyReports:
    def test_employee_creates_and_edits_own_report(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        h = env.headers(emp)

        r = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Shipped the landing page."},
            headers=h,
        )
        assert r.status_code == 201, r.text
        report = r.json()
        assert report["authorUid"] is not None
        assert report["status"] == "awaiting_review"

        # same-day second report → 409
        again = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "More work."},
            headers=h,
        )
        assert again.status_code == 409

        # edit own
        patched = env.client.patch(
            f"/api/v1/daily-reports/{report['id']}",
            json={"content": "Shipped the landing page + hero."},
            headers=h,
        )
        assert patched.status_code == 200
        assert patched.json()["content"] == "Shipped the landing page + hero."

    def test_employee_sees_only_own_reports(self, env):
        admin, aid = _admin(env)
        emp1 = _employee(env, aid)
        emp2 = _employee(env, aid)
        env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "From employee one"},
            headers=env.headers(emp1),
        )
        env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "From employee two"},
            headers=env.headers(emp2),
        )

        # each employee only gets their own, whatever query they send
        r1 = env.client.get(
            "/api/v1/daily-reports", headers=env.headers(emp1)
        ).json()["items"]
        assert len(r1) == 1
        assert r1[0]["content"] == "From employee one"

        spoofed = env.client.get(
            "/api/v1/daily-reports?authorUid=someone-else",
            headers=env.headers(emp1),
        ).json()["items"]
        assert len(spoofed) == 1  # still forced to own
        assert spoofed[0]["content"] == "From employee one"

        # owner sees both
        all_reports = env.client.get(
            "/api/v1/daily-reports", headers=env.headers(admin)
        ).json()["items"]
        assert len(all_reports) == 2

    def test_employee_cannot_edit_others_report(self, env):
        admin, aid = _admin(env)
        emp1 = _employee(env, aid)
        emp2 = _employee(env, aid)
        report = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Mine"},
            headers=env.headers(emp1),
        ).json()
        r = env.client.patch(
            f"/api/v1/daily-reports/{report['id']}",
            json={"content": "Hijacked"},
            headers=env.headers(emp2),
        )
        assert r.status_code == 404  # doesn't leak existence
        # owner also cannot edit content — review is comment-only
        r2 = env.client.patch(
            f"/api/v1/daily-reports/{report['id']}",
            json={"content": "Owner edit"},
            headers=env.headers(admin),
        )
        assert r2.status_code == 404

    def test_owner_reviews_with_comment_and_author_is_notified(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        report = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Done for today"},
            headers=env.headers(emp),
        ).json()

        r = env.client.post(
            f"/api/v1/daily-reports/{report['id']}/review",
            json={"comment": "Great — next time add metrics too."},
            headers=env.headers(admin),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "reviewed"
        assert body["reviewComment"] == "Great — next time add metrics too."
        assert body["reviewedBy"] is not None

        # author got a notification
        inbox = env.client.get(
            "/api/v1/notifications", headers=env.headers(emp)
        ).json()
        assert any(n["type"] == "report.reviewed" for n in inbox["items"])

        # employee cannot review
        assert env.client.post(
            f"/api/v1/daily-reports/{report['id']}/review",
            json={"comment": "self review"},
            headers=env.headers(emp),
        ).status_code == 403

    def test_validation_and_xss(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        # bad date
        assert env.client.post(
            "/api/v1/daily-reports",
            json={"date": "08-12-2026", "content": "x"}, headers=h,
        ).status_code == 422
        # empty content
        assert env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": ""}, headers=h,
        ).status_code == 422
        # oversize content
        assert env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "x" * 8001}, headers=h,
        ).status_code == 422

        # XSS round-trips as TEXT (React renders it, never executes)
        payload = "<script>alert('xss')</script><b>bold</b>"
        created = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-07", "content": payload}, headers=h,
        )
        assert created.status_code == 201
        assert created.json()["content"] == payload

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        report = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Secret plans"},
            headers=env.headers(token_a),
        ).json()
        # B cannot read, edit, or review A's report
        assert env.client.get(
            f"/api/v1/daily-reports/{report['id']}", headers=env.headers(token_b)
        ).status_code in (404, 405)
        assert env.client.patch(
            f"/api/v1/daily-reports/{report['id']}",
            json={"content": "x"}, headers=env.headers(token_b),
        ).status_code == 404
        assert env.client.post(
            f"/api/v1/daily-reports/{report['id']}/review",
            json={"comment": "x"}, headers=env.headers(token_b),
        ).status_code == 404
        # B's list never contains A's report
        items = env.client.get(
            "/api/v1/daily-reports", headers=env.headers(token_b)
        ).json()["items"]
        assert all(i["content"] != "Secret plans" for i in items)


class TestTimeEntries:
    def test_employee_logs_and_views_only_own_time(self, env):
        admin, aid = _admin(env)
        emp1 = _employee(env, aid)
        emp2 = _employee(env, aid)

        r = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 2.5, "note": "Kanban polish"},
            headers=env.headers(emp1),
        )
        assert r.status_code == 201, r.text
        entry = r.json()
        assert entry["hours"] == 2.5

        # emp1 sees own; asking for someone else's uid → 403
        mine = env.client.get("/api/v1/time-entries", headers=env.headers(emp1)).json()
        assert len(mine["items"]) == 1
        assert env.client.get(
            f"/api/v1/time-entries?uid={emp2}", headers=env.headers(emp1)
        ).status_code == 403

        # emp2 sees nothing
        theirs = env.client.get("/api/v1/time-entries", headers=env.headers(emp2)).json()
        assert theirs["items"] == []

        # owner sees the team's entries
        all_entries = env.client.get(
            "/api/v1/time-entries", headers=env.headers(admin)
        ).json()
        assert len(all_entries["items"]) == 1

    def test_hours_validation(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        for bad in (0, -1, 25, 100):
            r = env.client.post(
                "/api/v1/time-entries",
                json={"date": "2026-12-08", "hours": bad}, headers=h,
            )
            assert r.status_code == 422, f"hours={bad} should fail"
        # valid boundary
        r = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 24}, headers=h,
        )
        assert r.status_code == 201
        # bad date
        assert env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-13-01", "hours": 1}, headers=h,
        ).status_code == 422

    def test_edit_and_delete_own_only(self, env):
        admin, aid = _admin(env)
        emp1 = _employee(env, aid)
        emp2 = _employee(env, aid)
        entry = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 1},
            headers=env.headers(emp1),
        ).json()

        # emp2 cannot touch it (404, no existence leak)
        assert env.client.patch(
            f"/api/v1/time-entries/{entry['id']}",
            json={"hours": 9}, headers=env.headers(emp2),
        ).status_code == 404
        assert env.client.delete(
            f"/api/v1/time-entries/{entry['id']}", headers=env.headers(emp2)
        ).status_code == 404

        # owner can edit and delete (team management)
        patched = env.client.patch(
            f"/api/v1/time-entries/{entry['id']}",
            json={"hours": 3.5}, headers=env.headers(admin),
        )
        assert patched.status_code == 200
        assert patched.json()["hours"] == 3.5
        assert env.client.delete(
            f"/api/v1/time-entries/{entry['id']}", headers=env.headers(admin)
        ).status_code == 204

        # author deletes own
        own = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-07", "hours": 1},
            headers=env.headers(emp1),
        ).json()
        assert env.client.delete(
            f"/api/v1/time-entries/{own['id']}", headers=env.headers(emp1)
        ).status_code == 204

    def test_summary_totals(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        for hours in (1.5, 2.0, 3.25):
            env.client.post(
                "/api/v1/time-entries",
                json={"date": "2026-12-08", "hours": hours},
                headers=env.headers(emp),
            )
        # employee summary = own total
        s = env.client.get(
            "/api/v1/time-entries/summary", headers=env.headers(emp)
        ).json()
        assert s["totalHours"] == 6.75
        assert s["scopedTo"] != "all"  # scoped to the caller, not the team
        # date filter
        s2 = env.client.get(
            "/api/v1/time-entries/summary?from=2026-12-09",
            headers=env.headers(emp),
        ).json()
        assert s2["totalHours"] == 0
        # owner sees all
        s3 = env.client.get(
            "/api/v1/time-entries/summary", headers=env.headers(admin)
        ).json()
        assert s3["totalHours"] == 6.75

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        entry = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 4, "note": "client X work"},
            headers=env.headers(token_a),
        ).json()
        assert env.client.patch(
            f"/api/v1/time-entries/{entry['id']}",
            json={"hours": 0.1}, headers=env.headers(token_b),
        ).status_code == 404
        assert env.client.delete(
            f"/api/v1/time-entries/{entry['id']}", headers=env.headers(token_b)
        ).status_code == 404
        items = env.client.get(
            "/api/v1/time-entries", headers=env.headers(token_b)
        ).json()["items"]
        assert items == []
        s = env.client.get(
            "/api/v1/time-entries/summary", headers=env.headers(token_b)
        ).json()
        assert s["totalHours"] == 0

    def test_xss_note_roundtrips_as_text(self, env):
        token, _ = _admin(env)
        payload = '<img src=x onerror=alert(1)>'
        r = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-06", "hours": 1, "note": payload},
            headers=env.headers(token),
        )
        assert r.status_code == 201
        assert r.json()["note"] == payload

    def test_permission_toggle_denies_employee(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        roster = env.client.get(
            "/api/v1/employees", headers=env.headers(admin)
        ).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        env.client.patch(
            f"/api/v1/employees/{emp_uid}",
            json={"permissions": {"dailyReports:write": False, "timeEntries:write": False}},
            headers=env.headers(admin),
        )
        assert env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "x"},
            headers=env.headers(emp),
        ).status_code == 403
        assert env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 1},
            headers=env.headers(emp),
        ).status_code == 403

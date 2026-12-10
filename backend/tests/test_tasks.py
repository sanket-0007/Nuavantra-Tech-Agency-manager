"""Tasks & Kanban API — board statuses, CRUD, move, assign, comments, versions."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    token = env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)
    return token


class TestBoard:
    def test_default_statuses_returned(self, env):
        token, _ = _admin(env)
        r = env.client.get("/api/v1/board", headers=env.headers(token))
        assert r.status_code == 200
        keys = [s["key"] for s in r.json()["statuses"]]
        assert keys == ["todo", "in_progress", "review", "done"]

    def test_admin_can_add_rename_reorder_and_delete_custom_status(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        created = env.client.post(
            "/api/v1/board/statuses", json={"key": "blocked", "label": "Blocked", "color": "red"},
            headers=h,
        )
        assert created.status_code == 201
        keys = [s["key"] for s in created.json()["statuses"]]
        assert "blocked" in keys

        renamed = env.client.patch(
            "/api/v1/board/statuses/blocked", json={"label": "Blocked 🔴"}, headers=h
        )
        assert renamed.status_code == 200
        assert any(s["label"] == "Blocked 🔴" for s in renamed.json()["statuses"])

        all_keys = [s["key"] for s in renamed.json()["statuses"]]
        reordered = env.client.put(
            "/api/v1/board/statuses/reorder", json={"keys": list(reversed(all_keys))}, headers=h
        )
        assert reordered.status_code == 200
        assert [s["key"] for s in reordered.json()["statuses"]] == list(reversed(all_keys))

        deleted = env.client.delete("/api/v1/board/statuses/blocked", headers=h)
        assert deleted.status_code == 204

    def test_cannot_delete_system_status_or_duplicate_keys(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        assert env.client.delete("/api/v1/board/statuses/done", headers=h).status_code == 409
        dup = env.client.post(
            "/api/v1/board/statuses", json={"key": "todo", "label": "Dup"}, headers=h
        )
        assert dup.status_code == 409

    def test_cannot_delete_status_with_tasks(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        env.client.post(
            "/api/v1/board/statuses", json={"key": "blocked", "label": "Blocked"}, headers=h
        )
        task = env.client.post(
            "/api/v1/tasks", json={"title": "Stuck", "statusKey": "blocked"}, headers=h
        )
        assert task.status_code == 201
        r = env.client.delete("/api/v1/board/statuses/blocked", headers=h)
        assert r.status_code == 409
        assert r.json()["error"]["code"] == "STATUS_NOT_EMPTY"

    def test_employee_cannot_change_board_structure(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        r = env.client.post(
            "/api/v1/board/statuses", json={"key": "x", "label": "X"}, headers=env.headers(emp)
        )
        assert r.status_code == 403
        # but may READ the board
        assert env.client.get("/api/v1/board", headers=env.headers(emp)).status_code == 200


class TestTasks:
    def test_create_move_complete_flow(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        created = env.client.post(
            "/api/v1/tasks",
            json={"title": "Design hero", "priority": "high", "labels": ["design"],
                  "dueDate": "2026-12-31"},
            headers=h,
        )
        assert created.status_code == 201, created.text
        task = created.json()
        assert task["statusKey"] == "todo"
        assert task["version"] == 1
        tid = task["id"]

        moved = env.client.post(
            f"/api/v1/tasks/{tid}/move", json={"statusKey": "in_progress"}, headers=h
        )
        assert moved.status_code == 200
        assert moved.json()["statusKey"] == "in_progress"
        assert moved.json()["version"] == 2

        done = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        assert done.json()["completedAt"] is not None

        # moving out of done clears completedAt
        back = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "todo"}, headers=h)
        assert back.json()["completedAt"] is None

    def test_board_groups_tasks_by_status(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        for title, st in (("A", "todo"), ("B", "in_progress"), ("C", "review")):
            r = env.client.post("/api/v1/tasks", json={"title": title, "statusKey": st}, headers=h)
            assert r.status_code == 201
        board = env.client.get("/api/v1/tasks/board", headers=h).json()
        assert len(board["columns"]["todo"]) == 1
        assert len(board["columns"]["in_progress"]) == 1
        assert len(board["columns"]["review"]) == 1
        assert board["total"] == 3
        assert [s["key"] for s in board["board"]["statuses"]] == [
            "todo", "in_progress", "review", "done"
        ]

    def test_unknown_status_rejected(self, env):
        token, _ = _admin(env)
        r = env.client.post(
            "/api/v1/tasks", json={"title": "X", "statusKey": "nope"}, headers=env.headers(token)
        )
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "UNKNOWN_STATUS"

    def test_optimistic_version_conflict(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post("/api/v1/tasks", json={"title": "V"}, headers=h).json()["id"]
        first = env.client.patch(
            f"/api/v1/tasks/{tid}", json={"title": "V2", "expectedVersion": 1}, headers=h
        )
        assert first.status_code == 200
        stale = env.client.patch(
            f"/api/v1/tasks/{tid}", json={"title": "V3", "expectedVersion": 1}, headers=h
        )
        assert stale.status_code == 409
        assert stale.json()["error"]["code"] == "VERSION_CONFLICT"

    def test_versions_history_recorded(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post("/api/v1/tasks", json={"title": "H"}, headers=h).json()["id"]
        env.client.patch(f"/api/v1/tasks/{tid}", json={"title": "H2"}, headers=h)
        env.client.patch(f"/api/v1/tasks/{tid}", json={"priority": "urgent"}, headers=h)
        got = env.client.get(f"/api/v1/tasks/{tid}", headers=h).json()
        assert got["version"] == 3
        assert len(got["versions"]) == 2
        assert got["versions"][0]["changes"]["title"] == "H"

    def test_assign_and_bulk_assign(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        h = env.headers(token)
        t1 = env.client.post("/api/v1/tasks", json={"title": "T1"}, headers=h).json()["id"]
        t2 = env.client.post("/api/v1/tasks", json={"title": "T2"}, headers=h).json()["id"]
        emp_uid = emp  # token id equals uid in fake verifier
        # resolve real uid from employees list
        emp_list = env.client.get("/api/v1/employees", headers=h).json()["items"]
        emp_uid = next(u["uid"] for u in emp_list if u["role"] == "employee")

        single = env.client.post(
            f"/api/v1/tasks/{t1}/assign", json={"assigneeUid": emp_uid}, headers=h
        )
        assert single.json()["assigneeUid"] == emp_uid

        bulk = env.client.post(
            "/api/v1/tasks/bulk-assign",
            json={"taskIds": [t1, t2, "missing"], "assigneeUid": emp_uid},
            headers=h,
        )
        assert bulk.status_code == 200
        assert bulk.json()["count"] == 2
        assert "missing" not in bulk.json()["updated"]

        # employee sees the assignment
        mine = env.client.get(f"/api/v1/tasks?assignee={emp_uid}", headers=env.headers(emp))
        assert mine.status_code == 200
        assert {t["id"] for t in mine.json()["items"]} == {t1, t2}

    def test_comments_crud_and_permissions(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        h = env.headers(token)
        tid = env.client.post("/api/v1/tasks", json={"title": "C"}, headers=h).json()["id"]

        c = env.client.post(
            f"/api/v1/tasks/{tid}/comments", json={"body": "First pass ready"},
            headers=env.headers(emp),
        )
        assert c.status_code == 201
        cid = c.json()["id"]
        assert c.json()["authorUid"]

        listed = env.client.get(f"/api/v1/tasks/{tid}/comments", headers=h).json()["items"]
        assert len(listed) == 1

        # admin can delete anyone's comment
        assert env.client.delete(f"/api/v1/tasks/{tid}/comments/{cid}", headers=h).status_code == 204
        assert env.client.get(f"/api/v1/tasks/{tid}/comments", headers=h).json()["items"] == []

    def test_employee_cannot_delete_others_comment(self, env):
        token, aid = _admin(env)
        emp1 = env.register_user(f"e1-{uuid.uuid4().hex[:5]}", role="employee", agency_id=aid)
        emp2 = env.register_user(f"e2-{uuid.uuid4().hex[:5]}", role="employee", agency_id=aid)
        tid = env.client.post(
            "/api/v1/tasks", json={"title": "C"}, headers=env.headers(token)
        ).json()["id"]
        cid = env.client.post(
            f"/api/v1/tasks/{tid}/comments", json={"body": "mine"}, headers=env.headers(emp1)
        ).json()["id"]
        r = env.client.delete(f"/api/v1/tasks/{tid}/comments/{cid}", headers=env.headers(emp2))
        assert r.status_code == 403
        # owner can
        assert env.client.delete(
            f"/api/v1/tasks/{tid}/comments/{cid}", headers=env.headers(emp1)
        ).status_code == 204

    def test_checklist_replace(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post("/api/v1/tasks", json={"title": "Ch"}, headers=h).json()["id"]
        r = env.client.put(
            f"/api/v1/tasks/{tid}/checklist",
            json={"items": [
                {"text": "Wireframes", "done": True},
                {"text": "Hi-fi", "done": False},
                {"text": "   "},  # blank dropped
            ]},
            headers=h,
        )
        assert r.status_code == 200
        body = r.json()
        assert body["checklistTotal"] == 2
        assert body["checklistDone"] == 1

    def test_employee_can_manage_tasks(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        h = env.headers(emp)
        created = env.client.post("/api/v1/tasks", json={"title": "Emp task"}, headers=h)
        assert created.status_code == 201
        tid = created.json()["id"]
        moved = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        assert moved.status_code == 200
        assert env.client.delete(f"/api/v1/tasks/{tid}", headers=h).status_code == 204

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        tid = env.client.post(
            "/api/v1/tasks", json={"title": "Secret"}, headers=env.headers(token_a)
        ).json()["id"]
        assert env.client.get(f"/api/v1/tasks/{tid}", headers=env.headers(token_b)).status_code == 404
        assert env.client.post(
            f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=env.headers(token_b)
        ).status_code == 404

    def test_invalid_due_date_rejected(self, env):
        token, _ = _admin(env)
        r = env.client.post(
            "/api/v1/tasks", json={"title": "X", "dueDate": "not-a-date"},
            headers=env.headers(token),
        )
        assert r.status_code == 422


class TestTemplates:
    def test_template_crud_and_task_from_template(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        created = env.client.post(
            "/api/v1/task-templates",
            json={
                "name": "Monthly report",
                "title": "Prepare {month} report",
                "description": "Pull metrics + write summary",
                "priority": "high",
                "labels": ["report"],
                "checklist": [{"text": "Pull GA data"}, {"text": "Write summary"}],
            },
            headers=h,
        )
        assert created.status_code == 201, created.text
        tpl = created.json()
        assert tpl["name"] == "Monthly report"
        assert len(tpl["checklist"]) == 2

        listed = env.client.get("/api/v1/task-templates", headers=h).json()["items"]
        assert [t["id"] for t in listed] == [tpl["id"]]

        patched = env.client.patch(
            f"/api/v1/task-templates/{tpl['id']}", json={"priority": "urgent"}, headers=h
        )
        assert patched.json()["priority"] == "urgent"

        task = env.client.post(
            "/api/v1/tasks/from-template", json={"templateId": tpl["id"]}, headers=h
        )
        assert task.status_code == 201, task.text
        body = task.json()
        assert body["title"] == "Prepare {month} report"
        assert body["priority"] == "urgent"  # inherited from the patched template
        assert body["checklistTotal"] == 2
        assert body["labels"] == ["report"]

        override = env.client.post(
            "/api/v1/tasks/from-template",
            json={"templateId": tpl["id"], "titleOverride": "December report"},
            headers=h,
        )
        assert override.json()["title"] == "December report"

        assert env.client.delete(f"/api/v1/task-templates/{tpl['id']}", headers=h).status_code == 204
        assert env.client.get("/api/v1/task-templates", headers=h).json()["items"] == []

    def test_templates_are_tenant_scoped(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        tpl = env.client.post(
            "/api/v1/task-templates",
            json={"name": "Secret", "title": "Secret task"},
            headers=env.headers(token_a),
        ).json()
        r = env.client.patch(
            f"/api/v1/task-templates/{tpl['id']}", json={"name": "Hacked"},
            headers=env.headers(token_b),
        )
        assert r.status_code == 404

    def test_employee_can_use_templates(self, env):
        token, aid = _admin(env)
        emp = _employee(env, aid)
        tpl = env.client.post(
            "/api/v1/task-templates",
            json={"name": "Onboarding", "title": "Onboard client"},
            headers=env.headers(token),
        ).json()
        r = env.client.post(
            "/api/v1/tasks/from-template", json={"templateId": tpl["id"]},
            headers=env.headers(emp),
        )
        assert r.status_code == 201


class TestRecurring:
    def test_completing_recurring_task_spawns_next_occurrence(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post(
            "/api/v1/tasks",
            json={"title": "Weekly report", "recurrence": "weekly",
                  "dueDate": "2026-12-07", "priority": "medium"},
            headers=h,
        ).json()["id"]

        moved = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        assert moved.status_code == 200
        body = moved.json()
        assert body["recurringNextId"]
        next_id = body["recurringNextId"]

        nxt = env.client.get(f"/api/v1/tasks/{next_id}", headers=h).json()
        assert nxt["title"] == "Weekly report"
        assert nxt["statusKey"] == "todo"
        assert nxt["dueDate"] == "2026-12-14"  # +7 days
        assert nxt["recurrence"] == "weekly"
        assert nxt["parentTaskId"] == tid
        assert nxt["completedAt"] is None

    def test_non_recurring_completion_spawns_nothing(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post("/api/v1/tasks", json={"title": "Once"}, headers=h).json()["id"]
        moved = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        assert "recurringNextId" not in moved.json()

    def test_monthly_recurrence_clamps_day(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        tid = env.client.post(
            "/api/v1/tasks",
            json={"title": "Invoice run", "recurrence": "monthly", "dueDate": "2026-01-31"},
            headers=h,
        ).json()["id"]
        moved = env.client.post(f"/api/v1/tasks/{tid}/move", json={"statusKey": "done"}, headers=h)
        nxt = env.client.get(f"/api/v1/tasks/{moved.json()['recurringNextId']}", headers=h).json()
        assert nxt["dueDate"] == "2026-02-28"

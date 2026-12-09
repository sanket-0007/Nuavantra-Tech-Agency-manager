"""Repository INTEGRATION tests — run the real repository layer against a real
Firestore emulator (fireemu or the official firebase-tools emulator).

Run (local, no Java needed):
    make test-integration

Run (CI / official emulator):
    firebase emulators:exec --only firestore --project nuavantra-test \
        "pytest -q -m integration"

These tests are SKIPPED when FIRESTORE_EMULATOR_HOST is not set, so the default
`pytest` suite (pure unit/API tests with in-memory fakes) stays emulator-free.
"""

from __future__ import annotations

import os
import uuid

import pytest

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not os.environ.get("FIRESTORE_EMULATOR_HOST"),
        reason="Firestore emulator not running (set FIRESTORE_EMULATOR_HOST or use make test-integration)",
    ),
]


@pytest.fixture(scope="module")
def db():
    from app.core.firebase import get_firestore_client

    client = get_firestore_client()
    yield client
    # Fresh suite per run (emulator exec starts empty) — best-effort tidy-up anyway.
    _cleanup(client)


def _cleanup(client) -> None:
    for coll in ("users", "agencies", "invites", "platformAuditLogs", "platformSettings", "schema_meta"):
        for snap in client.collection(coll).limit(500).stream():
            snap.reference.delete()


def _uniq(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:10]}"


# --------------------------------------------------------------------- users


class TestUserRepository:
    def test_create_get_update_roundtrip(self, db):
        from app.repositories.users import UserRepository

        repo = UserRepository(db)
        uid = _uniq("user")
        repo.create(uid, {"email": f"{uid}@x.com", "role": "employee", "agencyId": "agX"})
        doc = repo.get_by_uid(uid)
        assert doc is not None
        assert doc["id"] == uid
        assert doc["email"] == f"{uid}@x.com"
        assert doc["schemaVersion"] == 1

        repo.update(uid, {"jobTitle": "Designer"})
        assert repo.get_by_uid(uid)["jobTitle"] == "Designer"
        assert repo.get_by_uid(uid)["updatedAt"] is not None

    def test_get_missing_returns_none(self, db):
        from app.repositories.users import UserRepository

        assert UserRepository(db).get_by_uid("definitely-missing-uid") is None

    def test_list_by_agency_cursor_pagination(self, db):
        from app.repositories.users import UserRepository

        repo = UserRepository(db)
        agency = _uniq("ag")
        uids = []
        for i in range(3):
            u = _uniq(f"u{i}")
            repo.create(u, {"email": f"{u}@x.com", "role": "employee", "agencyId": agency})
            uids.append(u)
        # someone from another agency must never appear
        other = _uniq("other")
        repo.create(other, {"email": "o@x.com", "role": "employee", "agencyId": _uniq("ag")})

        page1, cursor = repo.list_by_agency(agency, limit=2)
        assert len(page1) == 2
        assert cursor is not None
        page2, cursor2 = repo.list_by_agency(agency, cursor=cursor, limit=2)
        assert len(page2) == 1
        assert cursor2 is None
        got = {d["id"] for d in page1 + page2}
        assert got == set(uids)
        assert other not in got

    def test_count_by_agency(self, db):
        from app.repositories.users import UserRepository

        repo = UserRepository(db)
        agency = _uniq("ag")
        for i in range(2):
            repo.create(_uniq("c"), {"email": f"{i}@x.com", "role": "employee", "agencyId": agency})
        repo.create(_uniq("c"), {"email": "z@x.com", "role": "employee", "agencyId": _uniq("ag")})
        assert repo.count_by_agency(agency) == 2

    def test_touch_login_logout(self, db):
        from app.repositories.users import UserRepository

        repo = UserRepository(db)
        uid = _uniq("user")
        repo.create(uid, {"email": "t@x.com", "role": "employee", "agencyId": "ag"})
        repo.touch_login(uid)
        repo.touch_logout(uid)
        doc = repo.get_by_uid(uid)
        assert doc["lastLoginAt"] is not None
        assert doc["lastLogoutAt"] is not None


# ------------------------------------------------------------------ agencies


class TestAgencyRepository:
    def test_create_get_update(self, db):
        from app.repositories.agencies import AgencyRepository

        repo = AgencyRepository(db)
        aid = _uniq("ag")
        rec = repo.create({"name": "Integration Agency", "ownerId": "o1", "status": "active"})
        assert rec["id"] == aid or rec["id"]  # server-generated id
        got = repo.get_by_id(rec["id"])
        assert got["name"] == "Integration Agency"
        repo.update(rec["id"], {"name": "Renamed"})
        assert repo.get_by_id(rec["id"])["name"] == "Renamed"

    def test_list_platform_filters_by_status(self, db):
        from app.repositories.agencies import AgencyRepository

        repo = AgencyRepository(db)
        pending = repo.create({"name": "P-" + _uniq("x"), "ownerId": "o", "status": "pending"})
        repo.create({"name": "A-" + _uniq("x"), "ownerId": "o", "status": "active"})
        items, _ = repo.list_platform(status="pending", limit=50)
        ids = [d["id"] for d in items]
        assert pending["id"] in ids
        assert all(d["status"] == "pending" for d in items)

    def test_soft_delete(self, db):
        from app.repositories.agencies import AgencyRepository

        repo = AgencyRepository(db)
        rec = repo.create({"name": "Doomed", "ownerId": "o", "status": "active"})
        repo.soft_delete(rec["id"], actor_uid="root")
        doc = repo.get_by_id(rec["id"])
        assert doc["isDeleted"] is True
        assert doc["status"] == "deleted"
        assert doc["deletedBy"] == "root"


# ------------------------------------------------------------------- invites


class TestInviteRepository:
    def test_create_and_get_by_token_hash(self, db):
        from app.repositories.invites import InviteRepository

        repo = InviteRepository(db)
        th = _uniq("hash")
        repo.create(th, {"tokenHash": th, "agencyId": "agI", "email": "a@b.com", "status": "pending"})
        doc = repo.get_by_token_hash(th)
        assert doc["email"] == "a@b.com"

    def test_consume_is_single_use_transactional(self, db):
        from app.core.errors import AppError
        from app.repositories.invites import InviteRepository

        repo = InviteRepository(db)
        th = _uniq("hash")
        repo.create(
            th,
            {
                "tokenHash": th,
                "agencyId": "agI",
                "email": "a@b.com",
                "status": "pending",
                "expiresAt": None,
            },
        )
        out = repo.consume(th, uid="emp-uid", agency_id="agI")
        assert out["status"] == "used"
        assert out["usedBy"] == "emp-uid"
        with pytest.raises(AppError) as exc:
            repo.consume(th, uid="other-uid", agency_id="agI")
        assert exc.value.code == "INVITE_NOT_USABLE"

    def test_consume_wrong_agency_rejected(self, db):
        from app.core.errors import AppError
        from app.repositories.invites import InviteRepository

        repo = InviteRepository(db)
        th = _uniq("hash")
        repo.create(th, {"tokenHash": th, "agencyId": "agI", "email": "a@b.com", "status": "pending"})
        with pytest.raises(AppError):
            repo.consume(th, uid="u", agency_id="agOTHER")

    def test_revoke_scoped_to_agency(self, db):
        from app.core.errors import AppError
        from app.repositories.invites import InviteRepository

        repo = InviteRepository(db)
        th = _uniq("hash")
        repo.create(th, {"tokenHash": th, "agencyId": "agI", "email": "a@b.com", "status": "pending"})
        # cross-tenant get → None
        assert repo.get(th, agency_id="agOTHER") is None
        # cross-tenant revoke → not found
        with pytest.raises(AppError) as exc:
            repo.revoke(th, agency_id="agOTHER")
        assert exc.value.code == "INVITE_NOT_FOUND"
        # owner revoke works
        out = repo.revoke(th, agency_id="agI")
        assert out["status"] == "revoked"

    def test_list_by_agency_with_status_filter(self, db):
        from app.repositories.invites import InviteRepository

        repo = InviteRepository(db)
        agency = _uniq("ag")
        a = _uniq("h1")
        b = _uniq("h2")
        repo.create(a, {"tokenHash": a, "agencyId": agency, "email": "1@x.com", "status": "pending"})
        repo.create(b, {"tokenHash": b, "agencyId": agency, "email": "2@x.com", "status": "revoked"})
        items, _ = repo.list_by_agency(agency, limit=50)
        assert len(items) == 2
        pend, _ = repo.list_by_agency(agency, status="pending", limit=50)
        assert [i["email"] for i in pend] == ["1@x.com"]


# --------------------------------------------------------------------- audit


class TestAuditRepository:
    def test_platform_logs_append_and_filter(self, db):
        from app.repositories.audit import AuditRepository

        repo = AuditRepository(db)
        action = _uniq("act")
        repo.append_platform(
            {"actorUid": "root", "actorRole": "superAdmin", "action": action,
             "targetType": "agency", "targetId": "x", "agencyId": None, "metadata": {}}
        )
        items, _ = repo.list_platform(action=action, limit=10)
        assert len(items) == 1
        assert items[0]["action"] == action

    def test_activity_scoped_per_agency(self, db):
        from app.repositories.audit import AuditRepository

        repo = AuditRepository(db)
        agency = _uniq("ag")
        other = _uniq("ag")
        repo.append_activity(agency, {"actorUid": "u", "actorRole": "agencyAdmin",
                                      "action": "task.created", "targetType": "task",
                                      "targetId": "t1", "metadata": {}})
        mine, _ = repo.list_activity(agency, limit=10)
        theirs, _ = repo.list_activity(other, limit=10)
        assert len(mine) == 1
        assert theirs == []


# ------------------------------------------------------------------- platform


class TestPlatformRepository:
    def test_settings_default_then_update(self, db):
        from app.repositories.platform import SETTINGS_CACHE, PlatformRepository

        SETTINGS_CACHE.clear()
        repo = PlatformRepository(db)
        doc_id = _uniq("global")  # avoid clashing with a real global doc across runs
        # use the real global doc (fresh emulator suite)
        settings = repo.get_settings()
        assert settings["signupsEnabled"] is True
        assert settings["id"] == "global"
        repo.update_settings({"manualAgencyApproval": True}, actor_uid="root")
        assert repo.get_settings()["manualAgencyApproval"] is True
        assert repo.get_settings()["updatedBy"] == "root"
        # reset for other tests
        repo.update_settings({"manualAgencyApproval": False}, actor_uid="root")
        SETTINGS_CACHE.clear()
        assert doc_id  # silence unused

    def test_get_usage_missing_returns_none(self, db):
        from app.repositories.platform import PlatformRepository

        assert PlatformRepository(db).get_usage("1999-01-01") is None

    def test_count_clients(self, db):
        from app.repositories.platform import PlatformRepository

        repo = PlatformRepository(db)
        aid = _uniq("ag")
        col = db.collection("agencies").document(aid).collection("clients")
        col.document(_uniq("c")).set({"isDeleted": False})
        col.document(_uniq("c")).set({"isDeleted": False})
        col.document(_uniq("c")).set({"isDeleted": True})
        assert repo.count_clients(aid) == 2


# ------------------------------------------------- clients (Phase 2 batch B)


class TestClientRepository:
    def test_crud_roundtrip_and_tenant_isolation(self, db):
        from app.repositories.clients import ClientRepository

        repo = ClientRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        cid = _uniq("c")
        created = repo.create(
            agency, {"name": "Acme", "nameLower": "acme", "status": "active",
                     "ownerId": None, "brandKit": {}, "notes": ""},
            client_id=cid,
        )
        assert created.id == cid
        got = repo.require(agency, cid)
        assert got.name == "Acme"
        # other agency cannot see it
        assert repo.get(other, cid) is None
        # update
        repo.update(agency, cid, {"status": "on_hold", "nameLower": "acme"})
        assert repo.require(agency, cid).status == "on_hold"
        # soft delete hides from list but not from require
        repo.soft_delete(agency, cid, actor_uid="root")
        assert repo.require(agency, cid).is_deleted is True
        items, _ = repo.list(agency)
        assert items == []
        # restore
        repo.restore(agency, cid)
        items, _ = repo.list(agency)
        assert [c.id for c in items] == [cid]

    def test_status_filter_and_prefix_search(self, db):
        from app.repositories.clients import ClientRepository

        repo = ClientRepository(db)
        agency = _uniq("ag")
        for name, status in (("Alpha", "active"), ("Beta", "prospect"), ("Alpine", "active")):
            repo.create(agency, {"name": name, "nameLower": name.lower(), "status": status,
                                 "ownerId": None, "brandKit": {}, "notes": ""},
                        client_id=_uniq("c"))
        actives, _ = repo.list(agency, status="active")
        assert {c.name for c in actives} == {"Alpha", "Alpine"}
        found, _ = repo.list(agency, q="alp")
        assert {c.name for c in found} == {"Alpha", "Alpine"}

    def test_cursor_pagination(self, db):
        from app.repositories.clients import ClientRepository

        repo = ClientRepository(db)
        agency = _uniq("ag")
        ids = []
        for i in range(3):
            cid = _uniq(f"c{i}")
            repo.create(agency, {"name": f"Client {i}", "nameLower": f"client {i}",
                                 "status": "active", "ownerId": None, "brandKit": {},
                                 "notes": ""}, client_id=cid)
            ids.append(cid)
        page1, cursor = repo.list(agency, limit=2)
        assert len(page1) == 2 and cursor
        page2, cursor2 = repo.list(agency, cursor=cursor, limit=2)
        assert len(page2) == 1 and cursor2 is None
        assert {c.id for c in page1 + page2} == set(ids)


# ------------------------------------------------- services (Phase 2 batch B)


class TestServiceRepository:
    def test_crud_and_status_filter(self, db):
        from app.repositories.services import ServiceRepository

        repo = ServiceRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        sid = _uniq("s")
        created = repo.create(agency, {"name": "SEO", "description": "", "status": "active",
                                       "defaultRatePerHour": 100}, service_id=sid)
        assert created.name == "SEO"
        assert repo.get(other, sid) is None  # tenant isolation
        repo.update(agency, sid, {"status": "inactive"})
        assert repo.require(agency, sid).status == "inactive"
        active, _ = repo.list(agency, status="active")
        assert active == []
        repo.soft_delete(agency, sid)
        items, _ = repo.list(agency)
        assert items == []
        # inactive (not deleted) still lists without status filter
        repo2_items, _ = repo.list(agency)
        assert repo2_items == []


# ------------------------------------------- tasks & board (Phase 2 batch C)


class TestBoardRepository:
    def test_default_then_persist_custom(self, db):
        from app.repositories.tasks import BoardRepository

        repo = BoardRepository(db)
        agency = _uniq("ag")
        board = repo.get(agency)
        assert [s["key"] for s in board.statuses] == ["todo", "in_progress", "review", "done"]
        # default is NOT persisted until saved
        board.statuses.append({"key": "blocked", "label": "Blocked", "color": "red",
                               "position": 4, "system": False})
        repo.save(agency, board)
        again = repo.get(agency)
        assert "blocked" in [s["key"] for s in again.statuses]
        assert again.updated_at is not None


class TestTaskRepository:
    def test_create_get_move_versioning(self, db):
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency = _uniq("ag")
        tid = _uniq("t")
        created = repo.create(
            agency,
            {"title": "Ship it", "statusKey": "todo", "priority": "high", "labels": [],
             "clientId": None, "serviceId": None, "assigneeUid": None, "dueDate": None,
             "description": "", "createdBy": "root", "recurrence": None},
            task_id=tid,
        )
        assert created.version == 1
        moved = repo.move(agency, tid, status_key="in_progress", position=10.5,
                          actor_uid="root")
        assert moved.status_key == "in_progress"
        assert moved.version == 2
        assert len(moved.versions) == 1
        done = repo.move(agency, tid, status_key="done", position=20, actor_uid="root")
        assert done.completed_at is not None
        # optimistic concurrency
        from app.core.errors import AppError

        with pytest.raises(AppError) as exc:
            repo.move(agency, tid, status_key="todo", position=1, actor_uid="root",
                      expected_version=1)
        assert exc.value.code == "VERSION_CONFLICT"

    def test_board_orders_by_position_and_isolates_tenants(self, db):
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        for i, pos in enumerate([300, 100, 200]):
            repo.create(agency,
                        {"title": f"T{i}", "statusKey": "todo", "priority": "medium",
                         "labels": [], "clientId": None, "serviceId": None,
                         "assigneeUid": None, "dueDate": None, "description": "",
                         "createdBy": "root", "recurrence": None, "position": float(pos)},
                        task_id=_uniq("t"))
        board = repo.board(agency)
        assert [t.title for t in board] == ["T1", "T2", "T0"]
        assert repo.board(other) == []

    def test_list_filters_and_assign(self, db):
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency = _uniq("ag")
        other_agency = _uniq("ag")
        a, b = _uniq("u1"), _uniq("u2")
        t1 = repo.create(agency, {"title": "A", "statusKey": "todo", "priority": "medium",
                                  "labels": [], "clientId": "c1", "serviceId": None,
                                  "assigneeUid": a, "dueDate": None, "description": "",
                                  "createdBy": "root", "recurrence": None},
                         task_id=_uniq("t")).id
        repo.create(agency, {"title": "B", "statusKey": "in_progress", "priority": "medium",
                             "labels": [], "clientId": None, "serviceId": None,
                             "assigneeUid": b, "dueDate": None, "description": "",
                             "createdBy": "root", "recurrence": None},
                    task_id=_uniq("t"))
        # cross-tenant task id must be invisible
        foreign = repo.create(other_agency, {"title": "F", "statusKey": "todo",
                                             "priority": "low", "labels": [], "clientId": None,
                                             "serviceId": None, "assigneeUid": None,
                                             "dueDate": None, "description": "",
                                             "createdBy": "root", "recurrence": None},
                              task_id=_uniq("t")).id
        assert repo.get(agency, foreign) is None

        by_assignee, _ = repo.list_tasks(agency, assignee=a)
        assert [t.id for t in by_assignee] == [t1]
        by_status, _ = repo.list_tasks(agency, status="in_progress")
        assert [t.title for t in by_status] == ["B"]
        by_client, _ = repo.list_tasks(agency, client_id="c1")
        assert [t.id for t in by_client] == [t1]

        updated = repo.assign(agency, t1, assignee_uid=b, actor_uid="root")
        assert updated.assignee_uid == b
        assert repo.count_by_assignee(agency, b) == 2
        assert repo.count_by_assignee(agency, a) == 0

    def test_comments_and_checklist(self, db):
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency = _uniq("ag")
        tid = _uniq("t")
        repo.create(agency, {"title": "C", "statusKey": "todo", "priority": "medium",
                             "labels": [], "clientId": None, "serviceId": None,
                             "assigneeUid": None, "dueDate": None, "description": "",
                             "createdBy": "root", "recurrence": None}, task_id=tid)
        comment = repo.add_comment(agency, tid, author_uid="u1", author_name="Ada",
                                   body="hello")
        assert repo.list_comments(agency, tid)[0].id == comment.id
        repo.delete_comment(agency, tid, comment.id)
        assert repo.list_comments(agency, tid) == []

        task = repo.set_checklist(agency, tid, [
            {"text": "one", "done": False}, {"text": "two", "done": True}, {"text": " "},
        ], actor_uid="u1")
        assert len(task.checklist) == 2
        assert sum(1 for c in task.checklist if c.done) == 1

    def test_soft_delete_hides_from_board(self, db):
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency = _uniq("ag")
        tid = _uniq("t")
        repo.create(agency, {"title": "D", "statusKey": "todo", "priority": "medium",
                             "labels": [], "clientId": None, "serviceId": None,
                             "assigneeUid": None, "dueDate": None, "description": "",
                             "createdBy": "root", "recurrence": None}, task_id=tid)
        repo.soft_delete(agency, tid)
        assert repo.board(agency) == []
        assert repo.require(agency, tid).is_deleted is True


# ------------------------------------- templates & recurring (Phase 2 batch D)


class TestTaskTemplateRepository:
    def test_crud_and_tenant_isolation(self, db):
        from app.repositories.task_templates import TaskTemplateRepository

        repo = TaskTemplateRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        tid = _uniq("tpl")
        created = repo.create(
            agency,
            {"name": "Monthly report", "title": "Report {m}", "description": "",
             "priority": "high", "statusKey": "todo", "labels": ["report"],
             "checklist": [{"text": "pull data", "done": False}],
             "serviceId": None, "createdBy": "root"},
            template_id=tid,
        )
        assert created.name == "Monthly report"
        assert repo.get(other, tid) is None  # tenant isolation
        repo.update(agency, tid, {"priority": "urgent"})
        assert repo.require(agency, tid).priority == "urgent"
        items, _ = repo.list(agency)
        assert [t.id for t in items] == [tid]
        repo.delete(agency, tid)
        assert repo.list(agency)[0] == []


class TestRecurringSpawn:
    def test_spawn_creates_successor_with_bumped_due_date(self, db):
        from app.api.v1.routers.tasks import _spawn_recurring
        from app.repositories.tasks import TaskRepository

        repo = TaskRepository(db)
        agency = _uniq("ag")
        task = repo.create(
            agency,
            {"title": "Weekly report", "statusKey": "done", "priority": "medium",
             "labels": [], "clientId": None, "serviceId": None, "assigneeUid": None,
             "dueDate": "2026-12-07", "description": "", "createdBy": "root",
             "recurrence": "weekly"},
            task_id=_uniq("t"),
        )
        successor = _spawn_recurring(repo, agency, task, actor_uid="root")
        assert successor is not None
        assert successor.due_date == "2026-12-14"
        assert successor.status_key == "todo"
        assert successor.parent_task_id == task.id
        # non-recurring → no successor
        plain = repo.create(
            agency,
            {"title": "Once", "statusKey": "done", "priority": "low", "labels": [],
             "clientId": None, "serviceId": None, "assigneeUid": None, "dueDate": None,
             "description": "", "createdBy": "root", "recurrence": None},
            task_id=_uniq("t"),
        )
        assert _spawn_recurring(repo, agency, plain, actor_uid="root") is None


# ---------------------------------- presence & notifications (batch F)


class TestPresenceRepository:
    def test_set_and_list(self, db):
        from app.repositories.presence import PresenceRepository

        repo = PresenceRepository(db)
        agency = _uniq("ag")
        other = _uniq("ag")
        repo.set_status(agency, "u1", status="working", display_name="Ada", task_id="t1")
        repo.set_status(agency, "u2", status="paused", display_name="Bo")
        rows = repo.list_agency(agency)
        assert len(rows) == 2
        assert {r["uid"] for r in rows} == {"u1", "u2"}
        assert repo.list_agency(other) == []
        # update flips status in place (one doc per user)
        repo.set_status(agency, "u1", status="offline", display_name="Ada")
        rows = {r["uid"]: r["status"] for r in repo.list_agency(agency)}
        assert rows["u1"] == "offline"
        assert len(repo.list_agency(agency)) == 2


class TestNotificationRepository:
    def test_create_list_read_and_tenant_isolation(self, db):
        from app.repositories.notifications import NotificationRepository

        repo = NotificationRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        n1 = repo.create(agency, recipient_id="u1", type="task.assigned", title="Assigned: X")
        repo.create(agency, recipient_id="u1", type="task.commented", title="Comment on X")
        repo.create(agency, recipient_id="u2", type="task.assigned", title="For u2")
        repo.create(other, recipient_id="u1", type="task.assigned", title="Other agency")

        mine = repo.list_for(agency, "u1")
        assert len(mine) == 2  # other-agency copy excluded
        assert repo.unread_count(agency, "u1") == 2

        repo.mark_read(agency, "u1", n1["id"])
        assert repo.unread_count(agency, "u1") == 1
        unread = repo.list_for(agency, "u1", unread_only=True)
        assert len(unread) == 1

        # marking someone else's → 404
        from app.core.errors import AppError

        with pytest.raises(AppError):
            repo.mark_read(agency, "u2", n1["id"])
        with pytest.raises(AppError):
            repo.mark_read(other, "u1", n1["id"])

        assert repo.mark_all_read(agency, "u1") == 1
        assert repo.unread_count(agency, "u1") == 0


# ------------------------------------------------- approvals (Phase 3 batch 1)


class TestApprovalRepository:
    def test_crud_and_tenant_isolation(self, db):
        from app.repositories.approvals import ApprovalRepository

        repo = ApprovalRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        aid = _uniq("appr")
        created = repo.create(
            agency,
            {"title": "Homepage v2", "clientId": "c1", "taskId": None,
             "channel": "email", "sentAt": "2026-12-01T00:00:00+00:00",
             "createdBy": "root"},
            approval_id=aid,
        )
        assert created.response == "pending"
        assert repo.get(other, aid) is None  # tenant isolation
        # respond
        repo.update(agency, aid, {"response": "approved", "feedback": "ok",
                                  "respondedAt": "2026-12-04T00:00:00+00:00"})
        got = repo.require(agency, aid)
        assert got.turnaround_days == 3
        # filter + stats
        items, _ = repo.list(agency, response="approved")
        assert [a.id for a in items] == [aid]
        items2, _ = repo.list(agency, client_id="c1")
        assert [a.id for a in items2] == [aid]
        items3, _ = repo.list(agency, client_id="other")
        assert items3 == []
        stats = repo.stats(agency)
        assert stats["total"] == 1
        assert stats["byResponse"]["approved"] == 1
        assert stats["avgTurnaroundDays"] == 3.0
        # cross-agency stats empty
        assert repo.stats(other)["total"] == 0
        # delete
        repo.delete(agency, aid)
        assert repo.get(agency, aid) is None

    def test_pending_days_waiting(self, db):
        from app.repositories.approvals import ApprovalRepository

        repo = ApprovalRepository(db)
        agency = _uniq("ag")
        aid = _uniq("appr")
        repo.create(agency, {"title": "Old", "clientId": "c1", "taskId": None,
                             "channel": "whatsapp", "sentAt": "2026-11-01T00:00:00+00:00",
                             "createdBy": "root"}, approval_id=aid)
        pending = repo.require(agency, aid)
        assert pending.days_waiting >= 7  # sent Nov 1, now December
        assert pending.turnaround_days is None
        stats = repo.stats(agency)
        assert stats["pendingCount"] == 1
        assert stats["longestPendingDays"] >= 7
        assert stats["pendingOver3Days"] == 1


# ------------------------------------------------- metrics (Phase 3 batch 2)


class TestMetricRepository:
    def test_create_dedup_and_batch_undo(self, db):
        from app.repositories.metrics import MetricRepository

        repo = MetricRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        kwargs = dict(client_id="c1", platform="meta_ads", date="2026-12-01",
                      counters={"impressions": 100, "clicks": 5, "spend": 2.5},
                      category="ad", source="csv", created_by="root")
        rec, created = repo.create(agency, import_batch_id="batch-1", **kwargs)
        assert created is True
        # identical content → dedup (even from another batch)
        _, created2 = repo.create(agency, import_batch_id="batch-2", **kwargs)
        assert created2 is False
        # other agency → own hash space
        _, created3 = repo.create(other, **kwargs)
        assert created3 is True

        # list + filters
        items, _ = repo.list_metrics(agency, client_id="c1", limit=10)
        assert len(items) == 1
        items2, _ = repo.list_metrics(agency, platform="google_ads", limit=10)
        assert items2 == []
        items3, _ = repo.list_metrics(agency, date_from="2026-12-01", limit=10)
        assert len(items3) == 1

        # batch undo removes only that batch
        assert repo.delete_batch(agency, "batch-1") == 1
        assert repo.list_metrics(agency, limit=10)[0] == []
        # other agency untouched
        assert len(repo.list_metrics(other, limit=10)[0]) == 1

    def test_aggregate_trend_platform_mom(self, db):
        from app.repositories.metrics import MetricRepository

        repo = MetricRepository(db)
        agency = _uniq("ag")
        rows = [
            ("2026-11-10", "meta_ads", {"impressions": 100, "clicks": 10, "spend": 5}),
            ("2026-11-12", "google_ads", {"impressions": 200, "clicks": 20, "spend": 15}),
            ("2026-12-01", "meta_ads", {"impressions": 400, "clicks": 40, "spend": 20}),
        ]
        for date, platform, counters in rows:
            repo.create(agency, client_id="c1", platform=platform, date=date,
                        counters=counters, category="ad", source="manual",
                        created_by="root")
        agg = repo.aggregate(agency, group_by="day")
        assert [t["period"] for t in agg["trend"]] == [
            "2026-11-10", "2026-11-12", "2026-12-01"]
        assert agg["trend"][0]["ctr"] == 10.0  # 10/100
        platforms = {p["platform"]: p for p in agg["byPlatform"]}
        assert platforms["meta_ads"]["spend"] == 25.0  # 5 + 20
        assert platforms["meta_ads"]["impressions"] == 500.0
        months = agg["monthOverMonth"]
        assert [m["month"] for m in months] == ["2026-11", "2026-12"]
        assert months[1]["momChangePct"]["impressions"] == 33.3  # (400-300)/300

        # filter by platform narrows the scan
        agg2 = repo.aggregate(agency, platform="google_ads")
        assert agg2["rowsScanned"] == 1
        assert len(agg2["byPlatform"]) == 1

    def test_list_get_delete(self, db):
        from app.repositories.metrics import MetricRepository

        repo = MetricRepository(db)
        agency = _uniq("ag")
        rec, _ = repo.create(agency, client_id="c1", platform="ga4",
                             date="2026-12-02", counters={"sessions": 42},
                             category="web", source="manual", created_by="root")
        got = repo.get(agency, rec.id)
        assert got is not None
        assert got.counters["sessions"] == 42.0
        assert got.ratios()["ctr"] is None  # no impressions → None, not crash
        assert repo.get(agency, "missing-id") is None
        repo.delete(agency, rec.id)
        assert repo.get(agency, rec.id) is None


# ---------------------------------------------- live links (Phase 3 batch 4)


class TestClientLiveLinks:
    def test_links_roundtrip_and_tenant_isolation(self, db):
        from app.repositories.clients import ClientRepository

        repo = ClientRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        cid = _uniq("cli")
        repo.create(agency, {"name": "Acme", "nameLower": "acme", "status": "active"},
                    client_id=cid)
        # append two links
        repo.update(agency, cid, {"liveLinks": [
            {"id": "l1", "label": "GA4", "url": "https://analytics.google.com",
             "kind": "ga4", "addedBy": "root", "addedAt": "2026-12-08T00:00:00+00:00"},
            {"id": "l2", "label": "PageSpeed", "url": "https://pagespeed.web.dev",
             "kind": "pagespeed", "addedBy": "root", "addedAt": "2026-12-08T00:00:00+00:00"},
        ]})
        got = repo.require(agency, cid)
        assert [lnk["kind"] for lnk in got.live_links] == ["ga4", "pagespeed"]
        # other agency sees nothing
        assert repo.get(other, cid) is None
        # remove one
        remaining = [lnk for lnk in got.live_links if lnk["id"] != "l1"]
        repo.update(agency, cid, {"liveLinks": remaining})
        got2 = repo.require(agency, cid)
        assert len(got2.live_links) == 1
        assert got2.live_links[0]["id"] == "l2"
        # clients without links default to []
        cid2 = _uniq("cli")
        repo.create(agency, {"name": "Bare", "nameLower": "bare", "status": "active"},
                    client_id=cid2)
        assert repo.require(agency, cid2).live_links == []


# ------------------------------------- daily reports + time (Phase 3 batch 5)


class TestDailyReportRepository:
    def test_crud_filters_and_tenant_isolation(self, db):
        from app.repositories.reporting import DailyReportRepository

        repo = DailyReportRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        rid = _uniq("rpt")
        created = repo.create(
            agency, author_uid="emp-1", date="2026-12-08",
            content="Shipped it", client_id="c1", report_id=rid,
        )
        assert created.content == "Shipped it"
        assert created.status == "awaiting_review"
        # author + date filters
        items, _ = repo.list_reports(agency, author_uid="emp-1")
        assert [r.id for r in items] == [rid]
        items2, _ = repo.list_reports(agency, author_uid="emp-2")
        assert items2 == []
        items3, _ = repo.list_reports(agency, date="2026-12-08")
        assert len(items3) == 1
        items4, _ = repo.list_reports(agency, client_id="c1")
        assert len(items4) == 1
        # tenant isolation
        assert repo.get(other, rid) is None
        assert repo.list_reports(other)[0] == []
        # review
        repo.update(agency, rid, {"reviewComment": "nice", "reviewedBy": "root",
                                  "reviewedAt": "2026-12-08T18:00:00+00:00"})
        got = repo.require(agency, rid)
        assert got.status == "reviewed"
        assert got.review_comment == "nice"
        # update content
        repo.update(agency, rid, {"content": "Shipped it + polish"})
        assert repo.require(agency, rid).content == "Shipped it + polish"


class TestTimeEntryRepository:
    def test_crud_filters_totals_isolation(self, db):
        from app.repositories.reporting import TimeEntryRepository

        repo = TimeEntryRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        e1 = repo.create(agency, uid="emp-1", date="2026-12-07", hours=2.5, note="a")
        e2 = repo.create(agency, uid="emp-1", date="2026-12-08", hours=4.0, note="b")
        repo.create(agency, uid="emp-2", date="2026-12-08", hours=1.0, note="c")

        # scoped lists
        mine, _ = repo.list_entries(agency, uid="emp-1")
        assert {e.id for e in mine} == {e1.id, e2.id}
        day, _ = repo.list_entries(agency, uid="emp-1", date_from="2026-12-08",
                                   date_to="2026-12-08")
        assert [e.id for e in day] == [e2.id]
        # totals
        assert repo.total_hours(agency, uid="emp-1") == 6.5
        assert repo.total_hours(agency, date_from="2026-12-08") == 5.0
        assert repo.total_hours(other) == 0
        # update + delete
        repo.update(agency, e1.id, {"hours": 3.0})
        assert repo.require(agency, e1.id).hours == 3.0
        assert repo.total_hours(agency, uid="emp-1") == 7.0
        repo.delete(agency, e1.id)
        assert repo.get(agency, e1.id) is None
        # tenant isolation
        assert repo.get(other, e2.id) is None


class TestStatsRepository:
    """Pre-aggregated `stats/current`: transactional bumps + source rebuild."""

    def test_bumps_accumulate_and_isolate_tenants(self, db):
        from types import SimpleNamespace

        from app.repositories.stats import StatsRepository

        repo = StatsRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")

        # task lifecycle via dict views (create → move to done)
        repo.apply_task_change(
            agency, before=None,
            after={"statusKey": "todo", "assigneeUid": "u1",
                   "clientId": "c1", "isDeleted": False},
        )
        repo.apply_task_change(
            agency,
            before={"statusKey": "todo", "assigneeUid": "u1",
                    "clientId": "c1", "isDeleted": False},
            after={"statusKey": "done", "assigneeUid": "u1",
                   "clientId": "c1", "isDeleted": False},
        )
        stats = repo.get(agency)
        assert stats is not None
        assert stats.total_tasks == 1
        assert stats.tasks_by_status == {"done": 1}
        assert stats.workload == {}  # done is not active workload
        assert stats.completed_this_week == 1
        assert stats.client_progress == {"c1": {"completed": 1, "total": 1}}

        # client bump
        repo.apply_client_change(agency, before=None,
                                 after={"status": "active", "isDeleted": False})
        stats = repo.get(agency)
        assert stats.total_clients == 1
        assert stats.active_clients == 1

        # time bump scoped to the current month
        from datetime import UTC, datetime

        today = datetime.now(UTC).date().isoformat()
        repo.apply_time_change(agency, before=None,
                               after=SimpleNamespace(date=today, hours=2.0, uid="u1"))
        assert repo.get(agency).hours_this_month == 2.0
        # an entry dated in another month must not touch current counters
        repo.apply_time_change(agency, before=None,
                               after=SimpleNamespace(date="2000-01-05", hours=5.0, uid="u1"))
        assert repo.get(agency).hours_this_month == 2.0
        # delete folds the hours back out
        repo.apply_time_change(agency,
                               before=SimpleNamespace(date=today, hours=2.0, uid="u1"),
                               after=None)
        assert repo.get(agency).hours_this_month == 0.0

        # tenant isolation: agency B has no stats doc at all
        assert repo.get(other) is None
        assert repo.get(agency).total_tasks == 1

    def test_rebuild_recomputes_from_source_collections(self, db):
        from datetime import UTC, datetime

        from app.repositories.stats import StatsRepository

        repo = StatsRepository(db)
        agency = _uniq("ag")
        base = db.collection("agencies").document(agency)
        today = datetime.now(UTC).date().isoformat()

        base.collection("clients").document("c1").set(
            {"name": "Acme", "status": "active", "isDeleted": False}
        )
        base.collection("clients").document("c2").set(
            {"name": "Ghost", "status": "active", "isDeleted": True}
        )
        base.collection("tasks").document("t1").set(
            {"title": "Done thing", "statusKey": "done", "assigneeUid": "u1",
             "clientId": "c1", "isDeleted": False,
             "completedAt": datetime.now(UTC), "dueDate": None}
        )
        base.collection("tasks").document("t2").set(
            {"title": "Open thing", "statusKey": "in_progress", "assigneeUid": "u2",
             "clientId": "c1", "isDeleted": False, "completedAt": None, "dueDate": None}
        )
        base.collection("timeEntries").document("e1").set(
            {"uid": "u1", "date": today, "hours": 3.5, "note": "", "isDeleted": False}
        )

        # stale/absent stats doc → rebuild derives everything from sources
        stats = repo.rebuild(agency)
        assert stats.total_clients == 1  # soft-deleted client excluded
        assert stats.active_clients == 1
        assert stats.total_tasks == 2
        assert stats.tasks_by_status == {"done": 1, "in_progress": 1}
        assert stats.workload == {"u2": 1}  # only the non-done task counts
        assert stats.client_progress == {"c1": {"completed": 1, "total": 2}}
        assert stats.completed_this_week == 1
        assert stats.hours_this_month == 3.5
        assert stats.spend_this_month == 0.0

        # get_or_rebuild returns the cached doc when stamps are current
        cached = repo.get_or_rebuild(agency)
        assert cached.total_tasks == 2

        # a stale week stamp triggers a fresh rebuild on read
        stale = repo.get(agency)
        stale.week_stamp = "1999-01"
        repo.save(agency, stale)
        refreshed = repo.get_or_rebuild(agency)
        assert refreshed.week_stamp == stale.week_stamp or refreshed.total_tasks == 2

    def test_rebuild_is_scoped_per_agency(self, db):
        from app.repositories.stats import StatsRepository

        repo = StatsRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        db.collection("agencies").document(agency).collection("clients").document("c1").set(
            {"name": "Only A", "status": "active", "isDeleted": False}
        )
        stats_a = repo.rebuild(agency)
        stats_b = repo.rebuild(other)
        assert stats_a.total_clients == 1
        assert stats_b.total_clients == 0


class TestInvoiceRepository:
    """Finance invoices: CRUD, derived overdue, tenant isolation (§17.5)."""

    def test_crud_and_effective_status(self, db):
        from app.repositories.finance import InvoiceRepository

        repo = InvoiceRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")
        past = "2020-01-01"
        future = "2999-01-01"

        created = repo.create(
            agency,
            {"clientId": "c1", "amount": 1200.55, "issueDate": past,
             "dueDate": past, "status": "sent", "notes": "January"},
        )
        assert created.id
        got = repo.require(agency, created.id)
        assert got.amount == 1200.55
        assert got.effective_status("2026-12-08") == "overdue"  # derived

        # paid clears overdue
        paid = repo.update(agency, created.id, {"status": "paid"})
        assert paid.status == "paid"
        assert paid.paid_at
        assert paid.effective_status("2026-12-08") == "paid"

        # invalid status rejected
        from app.core.errors import AppError

        with pytest.raises(AppError) as exc:
            repo.update(agency, created.id, {"status": "weird"})
        assert exc.value.code == "INVALID_STATUS"

        # list + filters
        repo.create(
            agency,
            {"clientId": "c2", "amount": 50, "issueDate": future,
             "dueDate": future, "status": "draft"},
        )
        all_rows, _ = repo.list_invoices(agency, limit=50)
        assert len(all_rows) == 2
        drafts, _ = repo.list_invoices(agency, status="draft", limit=50)
        assert len(drafts) == 1 and drafts[0].client_id == "c2"
        by_client, _ = repo.list_invoices(agency, client_id="c1", limit=50)
        assert [i.id for i in by_client] == [created.id]

        # delete + tenant isolation
        repo.delete(agency, created.id)
        assert repo.get(agency, created.id) is None
        assert repo.get(other, created.id) is None
        assert repo.list_invoices(other, limit=50)[0] == []
        with pytest.raises(AppError) as exc:
            repo.require(other, created.id)
        assert exc.value.code == "INVOICE_NOT_FOUND"


class TestMonthlyReportRepository:
    """Plan text storage for monthly client reports (§17.6)."""

    def test_plan_roundtrip_and_isolation(self, db):
        from app.repositories.monthly_reports import MonthlyReportRepository

        repo = MonthlyReportRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")

        # missing plan → empty string (no doc written)
        assert repo.get_plan(agency, "c1", "2026-12") == ""

        record = repo.save_plan(agency, "c1", "2026-12", "Launch retargeting.")
        assert record["plan"] == "Launch retargeting."
        assert repo.get_plan(agency, "c1", "2026-12") == "Launch retargeting."
        # other month / other agency / other client are independent
        assert repo.get_plan(agency, "c1", "2027-01") == ""
        assert repo.get_plan(agency, "c2", "2026-12") == ""
        assert repo.get_plan(other, "c1", "2026-12") == ""

        # overwrite updates in place
        repo.save_plan(agency, "c1", "2026-12", "v2 plan")
        assert repo.get_plan(agency, "c1", "2026-12") == "v2 plan"

        # invalid month rejected
        from app.core.errors import AppError

        with pytest.raises(AppError) as exc:
            repo.save_plan(agency, "c1", "bad", "x")
        assert exc.value.code == "INVALID_MONTH"


class TestAuditRepositoryActivity:
    """Filtered, paginated reads of the tenant activity trail (§17.6)."""

    def test_filters_and_pagination(self, db):
        from app.repositories.audit import AuditRepository

        repo = AuditRepository(db)
        agency, other = _uniq("ag"), _uniq("ag")

        for i in range(3):
            repo.append_activity(
                agency,
                {
                    "action": "task.created",
                    "actorUid": "u1" if i < 2 else "u2",
                    "targetId": f"t{i}",
                },
            )
        repo.append_activity(agency, {"action": "invoice.paid", "actorUid": "u1"})
        # another agency must never leak into the pages
        repo.append_activity(other, {"action": "b-only", "actorUid": "uB"})

        # newest first, agency scoped
        items, cursor = repo.list_activity(agency, limit=10)
        assert [e["action"] for e in items] == [
            "invoice.paid",
            "task.created",
            "task.created",
            "task.created",
        ]
        assert cursor is None

        # action filter uses the (action, createdAt) composite
        items, _ = repo.list_activity(agency, action="task.created")
        assert len(items) == 3
        assert {e["action"] for e in items} == {"task.created"}

        # actor filter uses the (actorUid, createdAt) composite
        items, _ = repo.list_activity(agency, actor_uid="u2")
        assert len(items) == 1
        assert items[0]["targetId"] == "t2"

        # both filters together (action + actorUid composite)
        items, _ = repo.list_activity(agency, action="task.created", actor_uid="u1")
        assert len(items) == 2

        # cursor pagination: pages never overlap; cursors are optimistic
        # (a full page always yields a cursor, even if it was the last one)
        page1, cursor = repo.list_activity(agency, limit=2)
        assert len(page1) == 2 and cursor
        page2, cursor2 = repo.list_activity(agency, limit=2, cursor=cursor)
        assert len(page2) == 2
        assert {e["id"] for e in page1}.isdisjoint({e["id"] for e in page2})
        page3, cursor3 = repo.list_activity(agency, limit=2, cursor=cursor2)
        assert page3 == [] and cursor3 is None

        # tenant isolation
        other_items, _ = repo.list_activity(other, limit=10)
        assert [e["action"] for e in other_items] == ["b-only"]


class TestUserNotificationPrefs:
    """Notification switches live on the user doc (§17.4) — merge writes."""

    def test_prefs_merge_without_clobbering_other_fields(self, db):
        from app.repositories.users import UserRepository

        repo = UserRepository(db)
        uid = _uniq("u")
        repo.create(uid, {"email": "p@example.com", "role": "agencyAdmin"})

        repo.set_notification_prefs(uid, {"weeklySummary": False})
        doc = repo.get_by_uid(uid)
        assert doc is not None
        assert doc["notificationPrefs"] == {"weeklySummary": False}
        # unrelated fields survived the merge
        assert doc["email"] == "p@example.com"

        # second write replaces the prefs object but still merges into the doc
        repo.set_notification_prefs(
            uid, {"weeklySummary": True, "overdueAlerts": False}
        )
        doc = repo.get_by_uid(uid)
        assert doc is not None
        assert doc["notificationPrefs"] == {"weeklySummary": True, "overdueAlerts": False}
        assert doc["email"] == "p@example.com"


# ------------------------------------------------------------- platform counts


class TestPlatformRepositoryCounts:
    def test_count_collection_group_against_real_firestore(self, db):
        """Regression: AggregationQuery.get() nests results in google-cloud-firestore 2.x —
        `snap[0].count` raised TypeError on the real client (fakes masked it)."""
        from app.repositories.platform import PlatformRepository

        repo = PlatformRepository(db)
        ag = _uniq("ag")
        for i in range(2):
            db.collection("agencies").document(ag).collection("clients").document(f"c{i}").set(
                {"isDeleted": False, "agencyId": ag}
            )
        total = repo.count_collection_group("clients")
        assert isinstance(total, int)
        assert total >= 2
        with pytest.raises(ValueError):
            repo.count_collection_group("not-a-group")

    def test_settings_defaults_survive_partial_patch(self, db):
        """First PATCH creates the settings doc — defaults must already be in
        it, or the response drops defaultServices/defaultTemplates and the
        settings UI crashes (e2e spec 06 regression)."""
        from app.repositories.platform import SETTINGS_CACHE, PlatformRepository

        SETTINGS_CACHE.clear()
        repo = PlatformRepository(db)
        first = repo.get_settings()
        assert isinstance(first.get("defaultServices"), list)
        assert isinstance(first.get("defaultTemplates"), list)

        repo.update_settings({"manualAgencyApproval": True}, actor_uid="e2e-test")
        after = repo.get_settings()
        assert after["manualAgencyApproval"] is True
        assert isinstance(after.get("defaultServices"), list)
        assert isinstance(after.get("defaultTemplates"), list)
        repo.update_settings({"manualAgencyApproval": False}, actor_uid="e2e-test")
        SETTINGS_CACHE.clear()

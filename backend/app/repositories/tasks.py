"""TaskRepository + BoardRepository — Kanban work items with tenant isolation."""

from __future__ import annotations

import time
from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.models.task import VERSION_CAP, BoardConfig, Task, TaskComment
from app.repositories.base import fetch_page, server_now


class BoardRepository:
    """`agencies/{agencyId}/board/config` — the agency's Kanban statuses."""

    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _doc(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("board").document("config")

    def get(self, agency_id: str) -> BoardConfig:
        snap = self._doc(agency_id).get()
        if not snap.exists:
            return BoardConfig.default(agency_id)
        return BoardConfig.from_record(agency_id, snap.to_dict() or {})

    def save(self, agency_id: str, board: BoardConfig) -> BoardConfig:
        board.updated_at = server_now()
        self._doc(agency_id).set(board.to_record())
        return board


class TaskRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("tasks")

    # ------------------------------------------------------------- CRUD

    def create(self, agency_id: str, data: dict[str, Any], *, task_id: str | None = None) -> Task:
        task_id = task_id or new_doc_id()
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "position": float(data.get("position") or time.time() * 1000),
            "versions": [],
            "version": 1,
            "createdAt": now,
            "updatedAt": now,
            "completedAt": None,
            "isDeleted": False,
            "schemaVersion": 1,
        }
        self._col(agency_id).document(task_id).set(record)
        return Task.from_record(task_id, record)

    def get(self, agency_id: str, task_id: str) -> Task | None:
        snap = self._col(agency_id).document(task_id).get()
        if not snap.exists:
            return None
        return Task.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, task_id: str) -> Task:
        task = self.get(agency_id, task_id)
        if task is None:
            raise AppError("TASK_NOT_FOUND", "Task not found.", 404)
        return task

    def update(
        self,
        agency_id: str,
        task_id: str,
        changes: dict[str, Any],
        *,
        actor_uid: str,
        expected_version: int | None = None,
        extra_version_fields: dict[str, Any] | None = None,
    ) -> Task:
        """Patch with optimistic concurrency + bounded revision history."""
        existing = self.require(agency_id, task_id)
        if expected_version is not None and existing.version != expected_version:
            raise AppError(
                "VERSION_CONFLICT",
                "This task changed since you loaded it — refresh and try again.",
                409,
            )
        now = server_now()
        previous = {
            k: str(getattr(existing, {"statusKey": "status_key", "clientId": "client_id",
                                      "serviceId": "service_id", "assigneeUid": "assignee_uid",
                                      "dueDate": "due_date"}.get(k, k), ""))
            for k in changes
        }
        entry = {"at": now.isoformat(), "by": actor_uid, "changes": previous}
        versions = (existing.versions + [entry])[-VERSION_CAP:]
        payload = {
            **changes,
            "versions": versions,
            "version": existing.version + 1,
            "updatedAt": now,
            **(extra_version_fields or {}),
        }
        self._col(agency_id).document(task_id).update(payload)
        return self.require(agency_id, task_id)

    def soft_delete(self, agency_id: str, task_id: str) -> None:
        self._col(agency_id).document(task_id).update(
            {"isDeleted": True, "updatedAt": server_now()}
        )

    # ------------------------------------------------------------ Kanban

    def move(
        self,
        agency_id: str,
        task_id: str,
        *,
        status_key: str,
        position: float | None,
        actor_uid: str,
        expected_version: int | None = None,
    ) -> Task:
        existing = self.require(agency_id, task_id)
        if expected_version is not None and existing.version != expected_version:
            raise AppError(
                "VERSION_CONFLICT",
                "This task changed since you loaded it — refresh and try again.",
                409,
            )
        now = server_now()
        new_position = float(position) if position is not None else time.time() * 1000
        completed_at = None
        if status_key == "done" and existing.status_key != "done":
            completed_at = now
        elif status_key != "done":
            completed_at = None
        entry = {
            "at": now.isoformat(),
            "by": actor_uid,
            "changes": {"statusKey": existing.status_key, "position": str(existing.position)},
        }
        versions = (existing.versions + [entry])[-VERSION_CAP:]
        self._col(agency_id).document(task_id).update(
            {
                "statusKey": status_key,
                "position": new_position,
                "completedAt": completed_at,
                "versions": versions,
                "version": existing.version + 1,
                "updatedAt": now,
            }
        )
        return self.require(agency_id, task_id)

    def board(self, agency_id: str, *, limit: int = 500) -> list[Task]:
        """All live tasks for the Kanban, ordered by position."""
        col = self._col(agency_id)
        query = (
            col.where(filter=FieldFilter("agencyId", "==", agency_id))
            .where(filter=FieldFilter("isDeleted", "==", False))
            .order_by("position")
            .limit(limit)
        )
        return [Task.from_record(d.id, d.to_dict() or {}) for d in query.stream()]

    def list_tasks(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        assignee: str | None = None,
        client_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[Task], str | None]:
        col = self._col(agency_id)
        query: Any = col.where(filter=FieldFilter("agencyId", "==", agency_id)).where(
            filter=FieldFilter("isDeleted", "==", False)
        )
        if status:
            query = query.where(filter=FieldFilter("statusKey", "==", status))
        if assignee:
            query = query.where(filter=FieldFilter("assigneeUid", "==", assignee))
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        if status or assignee or client_id:
            # equality-filtered views: order by position requires composite indexes;
            # fetch then sort in memory for these bounded views (≤500).
            docs = list(query.limit(500).stream())
            docs.sort(key=lambda d: float((d.to_dict() or {}).get("position", 0)))
            start = 0
            if cursor:
                import base64

                last_id = base64.urlsafe_b64decode(cursor.encode()).decode()
                for i, d in enumerate(docs):
                    if d.id == last_id:
                        start = i + 1
                        break
            page = docs[start : start + limit]
            items = [Task.from_record(d.id, d.to_dict() or {}) for d in page]
            next_cursor = None
            if len(page) == limit and start + limit < len(docs):
                import base64

                next_cursor = base64.urlsafe_b64encode(page[-1].id.encode()).decode()
            return items, next_cursor
        return fetch_page(
            query, cursor=cursor, limit=limit,
            builder=lambda data, id_: Task.from_record(id_, data),
        )

    # ----------------------------------------------------- assign / bulk

    def assign(
        self, agency_id: str, task_id: str, *, assignee_uid: str | None, actor_uid: str
    ) -> Task:
        return self.update(
            agency_id, task_id, {"assigneeUid": assignee_uid}, actor_uid=actor_uid
        )

    def bulk_assign(
        self, agency_id: str, task_ids: list[str], *, assignee_uid: str | None, actor_uid: str
    ) -> list[str]:
        """Assign many tasks; returns ids actually updated (missing ones skipped)."""
        done: list[str] = []
        for task_id in task_ids:
            if self.get(agency_id, task_id) is not None:
                self.assign(agency_id, task_id, assignee_uid=assignee_uid, actor_uid=actor_uid)
                done.append(task_id)
        return done

    # ---------------------------------------------------------- comments

    def overdue(
        self, agency_id: str, *, today: str, limit: int = 20
    ) -> list[Task]:
        """Visible tasks with dueDate <= today (any status except done).

        Uses the (isDeleted, dueDate) composite; `done` is filtered in Python
        because Firestore allows only one range field per query.
        """
        col = self._col(agency_id)
        docs = list(
            col.where(filter=FieldFilter("isDeleted", "==", False))
            .where(filter=FieldFilter("dueDate", "<=", today))
            .order_by("dueDate")
            .limit(limit * 3)
            .stream()
        )
        items = [Task.from_record(d.id, d.to_dict() or {}) for d in docs]
        return [t for t in items if t.status_key != "done"][:limit]

    def list_comments(self, agency_id: str, task_id: str) -> list[TaskComment]:
        self.require(agency_id, task_id)
        col = self._col(agency_id).document(task_id).collection("comments")
        docs = list(col.order_by("createdAt").limit(500).stream())
        return [TaskComment.from_record(d.id, d.to_dict() or {}) for d in docs]

    def add_comment(
        self, agency_id: str, task_id: str, *, author_uid: str, author_name: str, body: str
    ) -> TaskComment:
        self.require(agency_id, task_id)
        comment_id = new_doc_id()
        record = TaskComment(
            id=comment_id,
            author_uid=author_uid,
            author_name=author_name,
            body=body,
            created_at=server_now(),
        ).to_record()
        self._col(agency_id).document(task_id).collection("comments").document(comment_id).set(record)
        # touch the task so boards can show "has activity"
        self._col(agency_id).document(task_id).update({"updatedAt": server_now()})
        return TaskComment.from_record(comment_id, record)

    def delete_comment(self, agency_id: str, task_id: str, comment_id: str) -> TaskComment:
        self.require(agency_id, task_id)
        ref = self._col(agency_id).document(task_id).collection("comments").document(comment_id)
        snap = ref.get()
        if not snap.exists:
            raise AppError("COMMENT_NOT_FOUND", "Comment not found.", 404)
        comment = TaskComment.from_record(snap.id, snap.to_dict() or {})
        ref.delete()
        return comment

    # --------------------------------------------------------- checklist

    def set_checklist(
        self, agency_id: str, task_id: str, items: list[dict[str, Any]], *, actor_uid: str
    ) -> Task:
        normalized = [
            {"id": it.get("id") or new_doc_id(), "text": str(it.get("text", ""))[:500],
             "done": bool(it.get("done", False))}
            for it in items
            if str(it.get("text", "")).strip()
        ][:200]
        return self.update(
            agency_id, task_id, {"checklist": normalized}, actor_uid=actor_uid
        )

    # ---------------------------------------------------------- counters

    def count_by_assignee(self, agency_id: str, assignee_uid: str) -> int:
        col = self._col(agency_id)
        snaps = (
            col.where(filter=FieldFilter("agencyId", "==", agency_id))
            .where(filter=FieldFilter("isDeleted", "==", False))
            .where(filter=FieldFilter("assigneeUid", "==", assignee_uid))
            .limit(500)
            .stream()
        )
        return sum(
            1
            for d in snaps
            if (d.to_dict() or {}).get("statusKey") not in ("done",)
        )

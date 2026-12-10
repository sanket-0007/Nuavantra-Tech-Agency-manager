"""Task documents — `agencies/{agencyId}/tasks/{taskId}`.

Kanban-shaped work items: statusKey points into the agency's board config
(`agencies/{agencyId}/board/config`), position gives intra-column order.
Every update appends to `versions[]` (bounded revision history).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.repositories.base import SCHEMA_VERSION

PRIORITIES = ("low", "medium", "high", "urgent")
VERSION_CAP = 50

# Brief §17 defaults — agencies may add/rename/reorder but these start the board.
DEFAULT_STATUSES: list[dict[str, Any]] = [
    {"key": "todo", "label": "To do", "color": "slate", "position": 0, "system": True},
    {"key": "in_progress", "label": "In progress", "color": "blue", "position": 1, "system": True},
    {"key": "review", "label": "Review", "color": "amber", "position": 2, "system": True},
    {"key": "done", "label": "Done", "color": "emerald", "position": 3, "system": True},
]


@dataclass(slots=True)
class ChecklistItem:
    id: str
    text: str
    done: bool = False

    def to_record(self) -> dict[str, Any]:
        return {"id": self.id, "text": self.text, "done": self.done}

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> ChecklistItem:
        return cls(id=data.get("id", ""), text=data.get("text", ""), done=bool(data.get("done")))


@dataclass(slots=True)
class TaskComment:
    id: str
    author_uid: str
    author_name: str
    body: str
    created_at: Any
    edited_at: Any = None

    def to_record(self) -> dict[str, Any]:
        return {
            "authorUid": self.author_uid,
            "authorName": self.author_name,
            "body": self.body,
            "createdAt": self.created_at,
            "editedAt": self.edited_at,
        }

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> TaskComment:
        return cls(
            id=id_,
            author_uid=data.get("authorUid", ""),
            author_name=data.get("authorName", ""),
            body=data.get("body", ""),
            created_at=data.get("createdAt"),
            edited_at=data.get("editedAt"),
        )


@dataclass(slots=True)
class Task:
    id: str
    agency_id: str
    title: str
    description: str
    status_key: str
    position: float
    client_id: str | None
    service_id: str | None
    assignee_uid: str | None
    priority: str
    due_date: Any
    labels: list[str]
    checklist: list[ChecklistItem]
    versions: list[dict[str, Any]]
    version: int
    created_by: str
    created_at: Any
    updated_at: Any
    completed_at: Any = None
    recurrence: str | None = None  # e.g. "weekly" | "monthly" | None
    parent_task_id: str | None = None  # chain for recurring instances
    is_deleted: bool = False
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> Task:
        return cls(
            id=id_,
            agency_id=data.get("agencyId", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            status_key=data.get("statusKey", "todo"),
            position=float(data.get("position", 0)),
            client_id=data.get("clientId"),
            service_id=data.get("serviceId"),
            assignee_uid=data.get("assigneeUid"),
            priority=data.get("priority", "medium"),
            due_date=data.get("dueDate"),
            labels=list(data.get("labels") or []),
            checklist=[ChecklistItem.from_record(c) for c in data.get("checklist") or []],
            versions=list(data.get("versions") or []),
            version=int(data.get("version", 1)),
            created_by=data.get("createdBy", ""),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
            completed_at=data.get("completedAt"),
            recurrence=data.get("recurrence"),
            parent_task_id=data.get("parentTaskId"),
            is_deleted=bool(data.get("isDeleted", False)),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "title": self.title,
            "description": self.description,
            "statusKey": self.status_key,
            "position": self.position,
            "clientId": self.client_id,
            "serviceId": self.service_id,
            "assigneeUid": self.assignee_uid,
            "priority": self.priority,
            "dueDate": self.due_date,
            "labels": self.labels,
            "checklist": [c.to_record() for c in self.checklist],
            "versions": self.versions,
            "version": self.version,
            "createdBy": self.created_by,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "completedAt": self.completed_at,
            "recurrence": self.recurrence,
            "parentTaskId": self.parent_task_id,
            "isDeleted": self.is_deleted,
            "schemaVersion": self.schema_version,
        }


@dataclass(slots=True)
class BoardConfig:
    """Agency Kanban board: ordered custom statuses."""

    agency_id: str
    statuses: list[dict[str, Any]] = field(default_factory=lambda: [dict(s) for s in DEFAULT_STATUSES])
    updated_at: Any = None
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def default(cls, agency_id: str) -> BoardConfig:
        return cls(agency_id=agency_id)

    @classmethod
    def from_record(cls, agency_id: str, data: dict[str, Any]) -> BoardConfig:
        statuses = data.get("statuses") or [dict(s) for s in DEFAULT_STATUSES]
        return cls(
            agency_id=agency_id,
            statuses=list(statuses),
            updated_at=data.get("updatedAt"),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "statuses": self.statuses,
            "updatedAt": self.updated_at,
            "schemaVersion": self.schema_version,
        }

    def keys(self) -> list[str]:
        return [s["key"] for s in sorted(self.statuses, key=lambda s: s.get("position", 0))]

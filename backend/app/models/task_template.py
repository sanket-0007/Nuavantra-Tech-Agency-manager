"""Task templates — `agencies/{agencyId}/taskTemplates/{templateId}`.

Reusable blueprints (title, description, checklist, labels, default status)
so recurring production work starts pre-filled.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.repositories.base import SCHEMA_VERSION


@dataclass(slots=True)
class TaskTemplate:
    id: str
    agency_id: str
    name: str
    title: str
    description: str
    priority: str
    status_key: str
    labels: list[str]
    checklist: list[dict[str, Any]]
    service_id: str | None
    created_by: str
    created_at: Any
    updated_at: Any
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> TaskTemplate:
        return cls(
            id=id_,
            agency_id=data.get("agencyId", ""),
            name=data.get("name", ""),
            title=data.get("title", ""),
            description=data.get("description", ""),
            priority=data.get("priority", "medium"),
            status_key=data.get("statusKey", "todo"),
            labels=list(data.get("labels") or []),
            checklist=list(data.get("checklist") or []),
            service_id=data.get("serviceId"),
            created_by=data.get("createdBy", ""),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "name": self.name,
            "title": self.title,
            "description": self.description,
            "priority": self.priority,
            "statusKey": self.status_key,
            "labels": self.labels,
            "checklist": self.checklist,
            "serviceId": self.service_id,
            "createdBy": self.created_by,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "schemaVersion": self.schema_version,
        }

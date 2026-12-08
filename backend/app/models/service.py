"""Service catalog documents — `agencies/{agencyId}/services/{serviceId}`.

The catalogue is shared with employees (read) for task/quote context; only
agency admins manage it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.repositories.base import SCHEMA_VERSION

SERVICE_STATUSES = ("active", "inactive")


@dataclass(slots=True)
class Service:
    id: str
    agency_id: str
    name: str
    description: str
    default_rate_per_hour: float | None
    status: str
    created_at: Any
    updated_at: Any
    is_deleted: bool = False
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> Service:
        return cls(
            id=id_,
            agency_id=data.get("agencyId", ""),
            name=data.get("name", ""),
            description=data.get("description", ""),
            default_rate_per_hour=data.get("defaultRatePerHour"),
            status=data.get("status", "active"),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
            is_deleted=bool(data.get("isDeleted", False)),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "name": self.name,
            "description": self.description,
            "defaultRatePerHour": self.default_rate_per_hour,
            "status": self.status,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "isDeleted": self.is_deleted,
            "schemaVersion": self.schema_version,
        }

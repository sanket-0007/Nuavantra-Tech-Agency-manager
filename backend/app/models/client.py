"""Client documents — `agencies/{agencyId}/clients/{clientId}`.

Read/write only from the Admin SDK (server): Firestore rules deny all direct
client access. Brand kit holds logos, colours, fonts and guidelines per client.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.repositories.base import SCHEMA_VERSION, server_now

CLIENT_STATUSES = ("prospect", "active", "on_hold", "churned")


@dataclass(slots=True)
class Client:
    id: str
    agency_id: str
    name: str
    status: str
    owner_id: str | None
    brand_kit: dict[str, Any]
    notes: str
    created_at: Any
    updated_at: Any
    live_links: list[dict[str, Any]] = field(default_factory=list)
    retainer_monthly: float = 0.0  # finance:read surfaces only (§17.5)
    deleted_at: Any = None
    deleted_by: str | None = None
    is_deleted: bool = False
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> Client:
        return cls(
            id=id_,
            agency_id=data.get("agencyId", ""),
            name=data.get("name", ""),
            status=data.get("status", "prospect"),
            owner_id=data.get("ownerId"),
            brand_kit=data.get("brandKit") or {},
            notes=data.get("notes", ""),
            live_links=list(data.get("liveLinks") or []),
            retainer_monthly=float(data.get("retainerMonthly") or 0),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
            deleted_at=data.get("deletedAt"),
            deleted_by=data.get("deletedBy"),
            is_deleted=bool(data.get("isDeleted", False)),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "name": self.name,
            "status": self.status,
            "ownerId": self.owner_id,
            "brandKit": self.brand_kit,
            "notes": self.notes,
            "liveLinks": self.live_links,
            "retainerMonthly": self.retainer_monthly,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "deletedAt": self.deleted_at,
            "deletedBy": self.deleted_by,
            "isDeleted": self.is_deleted,
            "schemaVersion": self.schema_version,
        }


@dataclass(slots=True)
class ClientMutation:
    """Audit-friendly change set produced by the service layer."""

    changes: dict[str, tuple[Any, Any]] = field(default_factory=dict)
    touched_at: Any = field(default_factory=server_now)

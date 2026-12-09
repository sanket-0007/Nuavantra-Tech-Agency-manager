"""Agency (tenant) records and payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.models.common import RecordModel, StrictModel


class AgencyLimits(StrictModel):
    maxEmployees: int = Field(default=5, ge=1, le=10_000)
    maxClients: int = Field(default=10, ge=1, le=100_000)


class AgencyRecord(RecordModel):
    name: str = Field(min_length=2, max_length=120)
    ownerId: str
    status: str = Field(default="active", pattern="^(pending|active|suspended|deleted)$")
    plan: str = Field(default="free")
    website: str | None = None
    logoUrl: str | None = None
    contactEmail: str | None = None
    limits: AgencyLimits = Field(default_factory=AgencyLimits)
    approvedAt: datetime | None = None
    suspendedAt: datetime | None = None
    suspensionReason: str | None = None
    internalNotes: str | None = None
    lastActivityAt: datetime | None = None
    isDeleted: bool = False
    deletedAt: datetime | None = None


class AgencyPatchRequest(StrictModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    website: str | None = Field(default=None, max_length=2048)
    logoUrl: str | None = Field(default=None, max_length=2048)
    contactEmail: str | None = Field(default=None, max_length=254)
    # Owner-defined client statuses (§17.4). None = leave unchanged;
    # [] clears back to system defaults. Validated in the router.
    customStatuses: list[str] | None = Field(default=None, max_length=10)


class AgencySummary(StrictModel):
    """What /auth/me and dashboards show about the workspace."""

    id: str
    name: str
    status: str
    plan: str
    website: str | None = None
    logoUrl: str | None = None
    createdAt: datetime | None = None
    customStatuses: list[str] = Field(default_factory=list)
    deletionRequestedAt: datetime | None = None
    limits: AgencyLimits = Field(default_factory=AgencyLimits)

    @classmethod
    def from_record(cls, doc: dict[str, Any]) -> AgencySummary:
        limits = doc.get("limits") or {}
        return cls(
            id=doc.get("id", ""),
            name=doc.get("name", ""),
            status=doc.get("status", "pending"),
            plan=doc.get("plan", "free"),
            website=doc.get("website"),
            logoUrl=doc.get("logoUrl"),
            createdAt=doc.get("createdAt"),
            customStatuses=list(doc.get("customStatuses") or []),
            deletionRequestedAt=doc.get("deletionRequestedAt"),
            limits=AgencyLimits(
                **{k: limits[k] for k in ("maxEmployees", "maxClients") if k in limits}
            ),
        )

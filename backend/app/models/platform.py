"""Platform-level (superAdmin) records and payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from app.models.common import RecordModel, StrictModel


class PlatformSettingsRecord(RecordModel):
    id: str = "global"
    manualAgencyApproval: bool = False
    signupsEnabled: bool = True
    maintenanceBannerEnabled: bool = False
    maintenanceBannerMessage: str = ""
    usageWarningThresholdPct: int = Field(default=80, ge=1, le=100)
    defaultServices: list[str] = Field(default_factory=list)
    updatedBy: str | None = None


class PlatformAuditLogRecord(RecordModel):
    id: str = ""
    actorUid: str = ""
    actorRole: str = ""
    action: str = Field(max_length=80)
    targetType: str = Field(max_length=40)
    targetId: str | None = None
    agencyId: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    requestId: str | None = None


class PlatformAgencyActionRequest(StrictModel):
    reason: str | None = Field(default=None, max_length=500)


class PlatformSettingsPatchRequest(StrictModel):
    manualAgencyApproval: bool | None = None
    signupsEnabled: bool | None = None
    maintenanceBannerEnabled: bool | None = None
    maintenanceBannerMessage: str | None = Field(default=None, max_length=500)
    usageWarningThresholdPct: int | None = Field(default=None, ge=1, le=100)
    defaultServices: list[str] | None = None


class PlatformAgencySummary(StrictModel):
    """Metadata-only view: superAdmin sees counts/metadata, not private client content."""

    id: str
    name: str
    status: str
    plan: str
    ownerId: str
    ownerEmail: str | None = None
    employeeCount: int = 0
    clientCount: int = 0
    createdAt: datetime | None = None
    lastActivityAt: datetime | None = None
    internalNotes: str | None = None
    suspensionReason: str | None = None

    @classmethod
    def from_record(cls, doc: dict[str, Any], **extra: Any) -> PlatformAgencySummary:
        base: dict[str, Any] = {
            "id": doc.get("id", ""),
            "name": doc.get("name", ""),
            "status": doc.get("status", "pending"),
            "plan": doc.get("plan", "free"),
            "ownerId": doc.get("ownerId", ""),
            "ownerEmail": doc.get("ownerEmail"),
            "employeeCount": int(doc.get("employeeCount", 0)),
            "clientCount": int(doc.get("clientCount", 0)),
            "createdAt": doc.get("createdAt"),
            "lastActivityAt": doc.get("lastActivityAt"),
            "internalNotes": doc.get("internalNotes"),
            "suspensionReason": doc.get("suspensionReason"),
        }
        base.update(extra)  # explicit extras (e.g. ownerEmail) win
        return cls(**base)


class UsageSnapshot(StrictModel):
    date: str
    estimatedReads: int = 0
    estimatedWrites: int = 0
    apiRequests: int = 0
    activeAgencies: int = 0
    storageBytesEstimate: int = 0
    hasData: bool = False

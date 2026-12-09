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
    defaultTemplates: list[str] = Field(default_factory=list)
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
    defaultTemplates: list[str] | None = None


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
    maxEmployees: int | None = None
    maxClients: int | None = None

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
            "maxEmployees": (doc.get("limits") or {}).get("maxEmployees"),
            "maxClients": (doc.get("limits") or {}).get("maxClients"),
        }
        base.update(extra)  # explicit extras (e.g. ownerEmail) win
        return cls(**base)


class PlatformLimitsPatchRequest(StrictModel):
    plan: str | None = Field(default=None, pattern="^[a-z]{2,20}$")
    maxEmployees: int | None = Field(default=None, ge=1, le=1000)
    maxClients: int | None = Field(default=None, ge=1, le=10000)


class PlatformNotesPatchRequest(StrictModel):
    internalNotes: str | None = Field(default=None, max_length=2000)


class PlatformSoftDeleteRequest(StrictModel):
    reason: str | None = Field(default=None, max_length=500)


class PlatformUserSummary(StrictModel):
    """Basic directory entry — no private content (§17.5)."""

    uid: str
    email: str = ""
    displayName: str | None = None
    role: str | None = None
    agencyId: str | None = None
    agencyName: str | None = None
    disabled: bool = False
    createdAt: datetime | None = None


class PlatformUserDisableRequest(StrictModel):
    disabled: bool


class AnnouncementRecord(StrictModel):
    id: str = ""
    title: str
    body: str
    enabled: bool = True
    createdAt: datetime | None = None
    createdBy: str | None = None
    updatedAt: datetime | None = None


class AnnouncementCreateRequest(StrictModel):
    title: str = Field(min_length=1, max_length=160)
    body: str = Field(min_length=1, max_length=2000)
    enabled: bool = True


class AnnouncementUpdateRequest(StrictModel):
    title: str | None = Field(default=None, min_length=1, max_length=160)
    body: str | None = Field(default=None, min_length=1, max_length=2000)
    enabled: bool | None = None


class PlatformDashboard(StrictModel):
    """Counts + usage indicators only — never agency private content."""

    agencies: dict[str, int] = Field(default_factory=dict)
    signupsPerWeek: list[dict[str, Any]] = Field(default_factory=list)
    users: dict[str, int] = Field(default_factory=dict)
    clientsTotal: int = 0
    tasksTotal: int = 0
    usage: UsageSnapshot | None = None
    freePlanLimits: dict[str, int] = Field(default_factory=dict)
    usageWarnings: list[dict[str, str]] = Field(default_factory=list)
    generatedAt: datetime | None = None


class UsageSnapshot(StrictModel):
    date: str
    estimatedReads: int = 0
    estimatedWrites: int = 0
    apiRequests: int = 0
    activeAgencies: int = 0
    storageBytesEstimate: int = 0
    hasData: bool = False

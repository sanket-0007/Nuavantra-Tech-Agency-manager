"""User profile records and employee-management payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import EmailStr, Field

from app.models.common import RecordModel, StrictModel


class UserRecord(RecordModel):
    uid: str
    email: EmailStr
    displayName: str | None = Field(default=None, max_length=120)
    role: str = Field(pattern="^(superAdmin|agencyAdmin|employee|client)$")
    agencyId: str | None = None
    jobTitle: str | None = Field(default=None, max_length=80)
    status: str = Field(default="active", pattern="^(active|disabled)$")
    permissions: dict[str, bool] = Field(default_factory=dict)
    emailVerified: bool = False
    mfaEnabled: bool = False
    mfaSecretEncrypted: str | None = None
    mfaRecoveryHashes: list[str] = Field(default_factory=list)
    mfaVerifiedAt: datetime | None = None
    costRateHourly: float | None = Field(default=None, ge=0, le=100_000)
    lastLoginAt: datetime | None = None
    lastLogoutAt: datetime | None = None
    isDeleted: bool = False
    deletedAt: datetime | None = None


class EmployeePatchRequest(StrictModel):
    """Owner-only edits to an employee inside the SAME agency."""

    jobTitle: str | None = Field(default=None, max_length=80)
    role: str | None = Field(default=None, pattern="^(agencyAdmin|employee)$")
    status: str | None = Field(default=None, pattern="^(active|disabled)$")
    permissions: dict[str, bool] | None = None
    costRateHourly: float | None = Field(default=None, ge=0, le=100_000)
    assignedClientIds: list[str] | None = None  # clients this employee may log against


class EmployeeSummary(StrictModel):
    """Safe projection returned to agency members (no secrets, no MFA material)."""

    uid: str
    email: str
    displayName: str | None = None
    role: str
    jobTitle: str | None = None
    status: str
    permissions: dict[str, bool] = Field(default_factory=dict)
    assignedClientIds: list[str] = Field(default_factory=list)
    lastLoginAt: datetime | None = None
    createdAt: datetime | None = None

    @classmethod
    def from_record(cls, doc: dict[str, Any]) -> EmployeeSummary:
        return cls(
            uid=doc.get("uid", doc.get("id", "")),
            email=doc.get("email", ""),
            displayName=doc.get("displayName"),
            role=doc.get("role", "employee"),
            jobTitle=doc.get("jobTitle"),
            status=doc.get("status", "active"),
            permissions=doc.get("permissions") or {},
            assignedClientIds=list(doc.get("assignedClientIds") or []),
            lastLoginAt=doc.get("lastLoginAt"),
            createdAt=doc.get("createdAt"),
        )

"""Employee invite records and payloads."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import EmailStr, Field

from app.models.common import RecordModel, StrictModel


class InviteRecord(RecordModel):
    """Document id == sha256(token) hex; the raw token is NEVER stored."""

    tokenHash: str
    agencyId: str
    email: EmailStr
    displayName: str | None = Field(default=None, max_length=120)
    jobTitle: str | None = Field(default=None, max_length=80)
    role: str = Field(default="employee")
    permissions: dict[str, bool] = Field(default_factory=dict)
    invitedBy: str = ""
    status: str = Field(default="pending", pattern="^(pending|used|revoked|expired)$")
    expiresAt: datetime | None = None
    usedBy: str | None = None
    usedAt: datetime | None = None
    revokedAt: datetime | None = None


class CreateInviteRequest(StrictModel):
    email: EmailStr
    displayName: str | None = Field(default=None, max_length=120)
    jobTitle: str | None = Field(default=None, max_length=80)
    permissions: dict[str, bool] | None = None


class AcceptInviteRequest(StrictModel):
    token: str = Field(min_length=32, max_length=256, pattern=r"^[A-Za-z0-9_\-]+$")
    displayName: str | None = Field(default=None, max_length=120)


class InviteCreatedResponse(StrictModel):
    id: str
    email: str
    jobTitle: str | None = None
    expiresAt: datetime | None = None
    # Raw token returned exactly once, at creation time, so the owner can share the link.
    token: str
    joinPath: str


class InviteSummary(StrictModel):
    id: str
    email: str
    displayName: str | None = None
    jobTitle: str | None = None
    status: str
    createdAt: datetime | None = None
    expiresAt: datetime | None = None
    usedAt: datetime | None = None

    @classmethod
    def from_record(cls, doc: dict[str, Any]) -> InviteSummary:
        return cls(
            id=doc.get("id", ""),
            email=doc.get("email", ""),
            displayName=doc.get("displayName"),
            jobTitle=doc.get("jobTitle"),
            status=doc.get("status", "pending"),
            createdAt=doc.get("createdAt"),
            expiresAt=doc.get("expiresAt"),
            usedAt=doc.get("usedAt"),
        )

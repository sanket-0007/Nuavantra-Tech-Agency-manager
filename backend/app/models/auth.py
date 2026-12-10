"""Auth request/response payloads."""

from __future__ import annotations

from datetime import datetime

from pydantic import Field, field_validator

from app.models.agency import AgencySummary
from app.models.common import StrictModel
from app.models.user import EmployeeSummary


class RegisterAgencyRequest(StrictModel):
    agencyName: str = Field(min_length=2, max_length=120)
    displayName: str | None = Field(default=None, max_length=120)
    website: str | None = Field(default=None, max_length=2048)
    tosAccepted: bool = False

    @field_validator("tosAccepted")
    @classmethod
    def _tos(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must accept the Terms of Service and Privacy Policy.")
        return v


class AcceptInvitePayload(StrictModel):
    """Alias kept for OpenAPI clarity; same shape as models.invite.AcceptInviteRequest."""

    token: str = Field(min_length=32, max_length=256, pattern=r"^[A-Za-z0-9_\-]+$")
    displayName: str | None = Field(default=None, max_length=120)


class MeResponse(StrictModel):
    user: EmployeeSummary
    agency: AgencySummary | None = None
    permissions: list[str] = []
    mfaEnabled: bool = False
    mfaRequired: bool = False  # superAdmin must complete TOTP before sensitive access


class SessionInfo(StrictModel):
    """What the settings → Security section shows (§17.4)."""

    uid: str
    email: str | None = None
    role: str
    agencyId: str | None = None
    permissions: list[str] = []
    mfaEnabled: bool = False
    accountCreatedAt: datetime | None = None
    lastLogoutAt: datetime | None = None


class NotificationPrefs(StrictModel):
    """Per-user notification switches written through the API (§17.4)."""

    dailyReportReminders: bool = True
    approvalRequests: bool = True
    taskAssignments: bool = True
    overdueAlerts: bool = True
    weeklySummary: bool = True


class LogoutEventRequest(StrictModel):
    client: str | None = Field(default=None, max_length=80)


class MfaCodeRequest(StrictModel):
    code: str = Field(min_length=6, max_length=64)


class MfaSetupResponse(StrictModel):
    secret: str
    otpauthUrl: str
    issuer: str = "Nuavantra Tech"


class MfaVerifyResponse(StrictModel):
    enabled: bool = True
    recoveryCodes: list[str] = []


class MfaChallengeResponse(StrictModel):
    verified: bool = True
    validUntil: datetime | None = None


class RegisterAgencyResponse(StrictModel):
    agency: AgencySummary
    user: EmployeeSummary


class AcceptInviteResponse(StrictModel):
    agency: AgencySummary
    user: EmployeeSummary


class OkResponse(StrictModel):
    status: str = "ok"

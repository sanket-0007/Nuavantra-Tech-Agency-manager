"""Auth business logic: agency registration, invite acceptance, /me, logout events."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.core.logging import get_logger, log_event
from app.core.permissions import effective_permissions
from app.core.security import ClaimsManager, VerifiedUser
from app.core.urls import validate_safe_url
from app.models.agency import AgencySummary
from app.models.auth import AcceptInvitePayload, MeResponse, RegisterAgencyRequest
from app.models.user import EmployeeSummary
from app.repositories.agencies import AgencyRepository
from app.repositories.audit import AuditRepository
from app.repositories.invites import InviteRepository
from app.repositories.platform import PlatformRepository
from app.repositories.services import ServiceRepository
from app.repositories.task_templates import TaskTemplateRepository
from app.repositories.users import UserRepository

logger = get_logger("nuavantra.auth")


def _new_id() -> str:
    from app.core.ids import new_doc_id

    return new_doc_id()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class AuthService:
    def __init__(
        self,
        users: UserRepository,
        agencies: AgencyRepository,
        invites: InviteRepository,
        platform: PlatformRepository,
        audit: AuditRepository,
        claims: ClaimsManager,
        services: ServiceRepository | None = None,
        templates: TaskTemplateRepository | None = None,
    ) -> None:
        self.users = users
        self.agencies = agencies
        self.invites = invites
        self.platform = platform
        self.audit = audit
        self.claims = claims
        self.services = services
        self.templates = templates

    # ---------------------------------------------------------------- register
    def register_agency(self, verified: VerifiedUser, payload: RegisterAgencyRequest) -> dict[str, Any]:
        platform_settings = self.platform.get_settings()
        if not platform_settings.get("signupsEnabled", True):
            raise AppError("SIGNUPS_DISABLED", "New agency signups are currently disabled.", 403)

        existing = self.users.get_by_uid(verified.uid)
        if existing and existing.get("agencyId"):
            raise AppError("ALREADY_REGISTERED", "This account already belongs to an agency.", 409)

        status = "pending" if platform_settings.get("manualAgencyApproval") else "active"
        now = datetime.now(UTC)
        website = (
            validate_safe_url(payload.website, field="website") if payload.website else None
        )
        agency = self.agencies.create(
            {
                "name": payload.agencyName,
                "ownerId": verified.uid,
                "status": status,
                "plan": "free",
                "website": website,
                "contactEmail": verified.email,
                "approvedAt": now if status == "active" else None,
                "createdBy": verified.uid,
            }
        )
        agency_id = agency["id"]

        user_fields: dict[str, Any] = {
            "email": verified.email or "",
            "displayName": payload.displayName,
            "role": "agencyAdmin",
            "agencyId": agency_id,
            "status": "active",
            "emailVerified": verified.email_verified,
            "permissions": {},
            "updatedAt": now,
        }
        if existing:
            self.users.update(verified.uid, user_fields)
        else:
            self.users.create(verified.uid, {**user_fields, "createdBy": verified.uid})

        # Custom claims are written only here, from server-side state.
        self.claims.set_claims(verified.uid, "agencyAdmin", agency_id)
        self._seed_workspace_defaults(agency_id, platform_settings)
        self.audit.append_platform(
            {
                "actorUid": verified.uid,
                "actorRole": "agencyAdmin",
                "action": "agency.registered",
                "targetType": "agency",
                "targetId": agency_id,
                "agencyId": agency_id,
                "metadata": {"agencyName": payload.agencyName, "status": status},
                "requestId": None,
            }
        )
        self.audit.append_activity(
            agency_id,
            {
                "actorUid": verified.uid,
                "actorRole": "agencyAdmin",
                "action": "agency.created",
                "targetType": "agency",
                "targetId": agency_id,
                "metadata": {"agencyName": payload.agencyName},
            },
        )
        log_event(logger, 20, "agency_registered", agency_id=agency_id, uid=verified.uid, status=status)
        return {"agency": agency, "user": self.users.get_by_uid(verified.uid)}

    def _seed_workspace_defaults(self, agency_id: str, settings: dict[str, Any]) -> None:
        """Apply platform default services + task templates to a new agency.

        Seeding is best-effort: a bad default must never fail registration.
        """
        from app.schemas.client import ServiceCreate
        from app.schemas.task import TemplateCreate

        for name in (settings.get("defaultServices") or [])[:20]:
            if not isinstance(name, str) or not name.strip():
                continue
            try:
                if self.services is None:
                    break
                data = ServiceCreate(name=name.strip()).model_dump()
                self.services.create(agency_id, data, service_id=_new_id())
            except Exception:  # pragma: no cover - defensive
                logger.warning("default_service_seed_failed", extra={"extra_fields": {"agencyId": agency_id}})
        for name in (settings.get("defaultTemplates") or [])[:20]:
            if not isinstance(name, str) or not name.strip():
                continue
            try:
                if self.templates is None:
                    break
                data = TemplateCreate(name=name.strip(), title=name.strip()).model_dump()
                self.templates.create(agency_id, data, template_id=_new_id())
            except Exception:  # pragma: no cover - defensive
                logger.warning("default_template_seed_failed", extra={"extra_fields": {"agencyId": agency_id}})

    # ----------------------------------------------------------- accept invite
    def accept_invite(self, verified: VerifiedUser, payload: AcceptInvitePayload) -> dict[str, Any]:
        if not verified.email:
            raise AppError("INVALID_TOKEN", "Authentication failed.", 401)
        token_hash = hash_token(payload.token)
        invite = self.invites.get_by_token_hash(token_hash)
        if invite is None or invite.get("status") != "pending":
            raise AppError("INVITE_NOT_FOUND", "This invite link is invalid or has expired.", 404)

        expires_at = invite.get("expiresAt")
        if isinstance(expires_at, datetime) and expires_at < datetime.now(UTC):
            raise AppError("INVITE_EXPIRED", "This invite link is invalid or has expired.", 410)

        invited_email = str(invite.get("email", "")).lower()
        if invited_email != verified.email.lower():
            raise AppError(
                "INVITE_EMAIL_MISMATCH",
                "This invite was issued to a different email address.",
                403,
            )

        agency_id = invite["agencyId"]
        agency = self.agencies.get_by_id(agency_id)
        if agency is None or agency.get("status") in ("deleted", "suspended"):
            raise AppError("INVITE_NOT_FOUND", "This invite link is invalid or has expired.", 404)

        existing = self.users.get_by_uid(verified.uid)
        if existing and existing.get("agencyId") and existing.get("agencyId") != agency_id:
            raise AppError("ALREADY_REGISTERED", "This account already belongs to an agency.", 409)

        # Single-use consumption (transactional) BEFORE creating the profile.
        self.invites.consume(token_hash, uid=verified.uid, agency_id=agency_id)

        now = datetime.now(UTC)
        user_fields: dict[str, Any] = {
            "email": verified.email,
            "displayName": payload.displayName or invite.get("displayName") or (existing or {}).get("displayName"),
            "role": "employee",
            "agencyId": agency_id,
            "jobTitle": invite.get("jobTitle"),
            "status": "active",
            "emailVerified": verified.email_verified,
            "permissions": invite.get("permissions") or {},
            "updatedAt": now,
        }
        if existing:
            self.users.update(verified.uid, user_fields)
        else:
            self.users.create(verified.uid, {**user_fields, "createdBy": invite.get("invitedBy") or "system"})

        self.claims.set_claims(verified.uid, "employee", agency_id)
        self.audit.append_activity(
            agency_id,
            {
                "actorUid": verified.uid,
                "actorRole": "employee",
                "action": "employee.joined",
                "targetType": "user",
                "targetId": verified.uid,
                "metadata": {"jobTitle": invite.get("jobTitle"), "email": invite.get("email")},
            },
        )
        log_event(logger, 20, "invite_accepted", agency_id=agency_id, uid=verified.uid)
        return {"agency": agency, "user": self.users.get_by_uid(verified.uid)}

    # --------------------------------------------------------------------- me
    def me(self, *, uid: str, role: str, agency_id: str | None, user_doc: dict | None,
           agency_doc: dict | None) -> MeResponse:
        user_doc = user_doc or {}
        agency_summary = None
        if agency_doc:
            agency_summary = AgencySummary.from_record(
                {**agency_doc, "id": agency_doc.get("id", agency_id or "")}
            )
        perms = effective_permissions(role, user_doc.get("permissions") or {})
        mfa_enabled = bool(user_doc.get("mfaEnabled"))
        verified_at = user_doc.get("mfaVerifiedAt")
        fresh = (
            isinstance(verified_at, datetime)
            and datetime.now(UTC) - verified_at < timedelta(minutes=10)
        )
        return MeResponse(
            user=EmployeeSummary.from_record(
                {**user_doc, "uid": uid, "role": role, "agencyId": agency_id}
            ),
            agency=agency_summary,
            permissions=sorted(p.value for p in perms),
            mfaEnabled=mfa_enabled,
            mfaRequired=(role == "superAdmin" and not (mfa_enabled and fresh)),
        )

    # ---------------------------------------------------------------- logout
    def logout_event(self, *, uid: str, role: str, agency_id: str | None) -> None:
        self.users.touch_logout(uid)
        if agency_id:
            self.audit.append_activity(
                agency_id,
                {
                    "actorUid": uid,
                    "actorRole": role,
                    "action": "auth.logout",
                    "targetType": "user",
                    "targetId": uid,
                    "metadata": {},
                },
            )

"""Employee invite creation/listing/revocation (tokens hashed at rest, single use)."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.core.ids import validate_doc_id
from app.core.logging import get_logger, log_event
from app.models.invite import CreateInviteRequest, InviteCreatedResponse, InviteSummary
from app.repositories.agencies import AgencyRepository
from app.repositories.audit import AuditRepository
from app.repositories.invites import InviteRepository
from app.repositories.users import UserRepository
from app.services.auth_service import hash_token

logger = get_logger("nuavantra.invites")

INVITE_TTL_DAYS = 7


class InviteService:
    def __init__(
        self,
        invites: InviteRepository,
        users: UserRepository,
        agencies: AgencyRepository,
        audit: AuditRepository,
    ) -> None:
        self.invites = invites
        self.users = users
        self.agencies = agencies
        self.audit = audit

    def create(
        self, *, agency_id: str, actor_uid: str, actor_role: str, payload: CreateInviteRequest
    ) -> InviteCreatedResponse:
        agency = self.agencies.get_by_id(agency_id)
        if agency is None:
            raise AppError("AGENCY_NOT_FOUND", "Your workspace is not available.", 404)
        max_employees = int((agency.get("limits") or {}).get("maxEmployees", 5))
        current = self.users.count_by_agency(agency_id)
        if current >= max_employees:
            raise AppError(
                "EMPLOYEE_LIMIT_REACHED",
                f"This agency has reached its employee limit ({max_employees}).",
                409,
            )

        email = payload.email.lower()
        token = secrets.token_urlsafe(32)  # >= 32 bytes entropy
        token_hash = hash_token(token)
        now = datetime.now(UTC)
        expires_at = now + timedelta(days=INVITE_TTL_DAYS)

        self.invites.create(
            token_hash,
            {
                "tokenHash": token_hash,
                "agencyId": agency_id,
                "email": email,
                "displayName": payload.displayName,
                "jobTitle": payload.jobTitle,
                "role": "employee",
                "permissions": payload.permissions or {},
                "invitedBy": actor_uid,
                "status": "pending",
                "expiresAt": expires_at,
                "usedBy": None,
                "usedAt": None,
                "revokedAt": None,
                "createdBy": actor_uid,
            },
        )
        self.audit.append_activity(
            agency_id,
            {
                "actorUid": actor_uid,
                "actorRole": actor_role,
                "action": "invite.created",
                "targetType": "invite",
                "targetId": token_hash,
                "metadata": {"email": email, "jobTitle": payload.jobTitle},
            },
        )
        log_event(logger, 20, "invite_created", agency_id=agency_id, invite_id=token_hash)
        return InviteCreatedResponse(
            id=token_hash,
            email=email,
            jobTitle=payload.jobTitle,
            expiresAt=expires_at,
            token=token,  # returned exactly once, never stored
            joinPath=f"/join/{token}",
        )

    def list(
        self, *, agency_id: str, status: str | None, cursor: str | None, limit: int
    ) -> dict[str, Any]:
        items, next_cursor = self.invites.list_by_agency(
            agency_id, status=status, cursor=cursor, limit=limit
        )
        return {
            "items": [InviteSummary.from_record(i).model_dump(mode="json") for i in items],
            "nextCursor": next_cursor,
        }

    def revoke(self, *, agency_id: str, invite_id: str, actor_uid: str, actor_role: str) -> dict[str, Any]:
        validate_doc_id(invite_id, field="inviteId")
        self.invites.revoke(invite_id, agency_id=agency_id)  # scoped inside (tenant isolation)
        self.audit.append_activity(
            agency_id,
            {
                "actorUid": actor_uid,
                "actorRole": actor_role,
                "action": "invite.revoked",
                "targetType": "invite",
                "targetId": invite_id,
                "metadata": {},
            },
        )
        return {"id": invite_id, "status": "revoked"}

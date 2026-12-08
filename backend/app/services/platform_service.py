"""Platform (superAdmin) actions: agency approval/suspension, usage, settings, audit."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from app.core.errors import AppError
from app.core.ids import validate_doc_id
from app.core.logging import get_logger, log_event
from app.models.platform import PlatformAgencyActionRequest, PlatformAgencySummary, UsageSnapshot
from app.repositories.agencies import AgencyRepository
from app.repositories.audit import AuditRepository
from app.repositories.platform import PlatformRepository
from app.repositories.users import UserRepository

logger = get_logger("nuavan.platform")


class PlatformService:
    def __init__(
        self,
        agencies: AgencyRepository,
        users: UserRepository,
        platform: PlatformRepository,
        audit: AuditRepository,
    ) -> None:
        self.agencies = agencies
        self.users = users
        self.platform = platform
        self.audit = audit

    def list_agencies(
        self, *, status: str | None, cursor: str | None, limit: int
    ) -> dict[str, Any]:
        items, next_cursor = self.agencies.list_platform(status=status, cursor=cursor, limit=limit)
        out = []
        for doc in items:
            summary = PlatformAgencySummary.from_record(doc)
            summary.employeeCount = self.users.count_by_agency(doc.get("id", ""))
            out.append(summary)
        return {"items": [s.model_dump(mode="json") for s in out], "nextCursor": next_cursor}

    def agency_detail(self, agency_id: str) -> PlatformAgencySummary:
        validate_doc_id(agency_id, field="agencyId")
        doc = self.agencies.get_by_id(agency_id)
        if doc is None or doc.get("isDeleted"):
            raise AppError("AGENCY_NOT_FOUND", "Agency not found.", 404)
        owner = self.users.get_by_uid(doc.get("ownerId", ""))
        summary = PlatformAgencySummary.from_record(
            doc, ownerEmail=(owner or {}).get("email")
        )
        summary.employeeCount = self.users.count_by_agency(agency_id)
        summary.clientCount = self.platform.count_clients(agency_id)
        return summary

    def set_status(
        self,
        agency_id: str,
        *,
        action: str,
        payload: PlatformAgencyActionRequest,
        actor_uid: str,
    ) -> PlatformAgencySummary:
        validate_doc_id(agency_id, field="agencyId")
        doc = self.agencies.get_by_id(agency_id)
        if doc is None or doc.get("isDeleted"):
            raise AppError("AGENCY_NOT_FOUND", "Agency not found.", 404)
        now = datetime.now(UTC)
        current = doc.get("status")

        if action == "approve":
            if current == "active":
                raise AppError("ALREADY_ACTIVE", "This agency is already active.", 409)
            if current not in ("pending", "suspended"):
                raise AppError("INVALID_STATUS_CHANGE", "This agency cannot be approved.", 409)
            fields: dict[str, Any] = {"status": "active", "approvedAt": now, "suspensionReason": None}
            log_action = "agency.approved"
        elif action == "suspend":
            if current == "suspended":
                raise AppError("ALREADY_SUSPENDED", "This agency is already suspended.", 409)
            if current == "deleted":
                raise AppError("INVALID_STATUS_CHANGE", "This agency cannot be suspended.", 409)
            fields = {
                "status": "suspended",
                "suspendedAt": now,
                "suspensionReason": payload.reason or "Suspended by platform operator",
            }
            log_action = "agency.suspended"
        elif action == "reactivate":
            if current != "suspended":
                raise AppError("INVALID_STATUS_CHANGE", "Only suspended agencies can be reactivated.", 409)
            fields = {"status": "active", "suspendedAt": None, "suspensionReason": None}
            log_action = "agency.reactivated"
        else:
            raise AppError("INVALID_ACTION", "Unknown action.", 422)

        self.agencies.update(agency_id, fields)
        # Suspension blocks every member immediately: status is re-checked on EVERY
        # request with no cache in production (and sessions are revoked below).
        if action in ("suspend", "reactivate"):
            self._revoke_members(agency_id)

        self.audit.append_platform(
            {
                "actorUid": actor_uid,
                "actorRole": "superAdmin",
                "action": log_action,
                "targetType": "agency",
                "targetId": agency_id,
                "agencyId": agency_id,
                "metadata": {"reason": payload.reason, "from": current, "to": fields["status"]},
                "requestId": None,
            }
        )
        log_event(logger, 20, log_action, agency_id=agency_id, actor=actor_uid)
        return self.agency_detail(agency_id)

    def _revoke_members(self, agency_id: str) -> None:
        """Best-effort session revocation for all members (bounded scan)."""
        members, _ = self.users.list_by_agency(agency_id, limit=100)
        for member in members:
            try:
                from app.core.firebase import get_auth_admin

                get_auth_admin().revoke_refresh_tokens(member.get("uid", member.get("id", "")))
            except Exception:  # pragma: no cover - emulator / offline
                logger.warning("revoke_failed", extra={"extra_fields": {"uid": member.get("uid")}})

    def usage(self, *, date: str) -> UsageSnapshot:
        doc = self.platform.get_usage(date)
        if not doc:
            return UsageSnapshot(date=date, hasData=False)
        return UsageSnapshot(
            date=date,
            estimatedReads=int(doc.get("estimatedReads", 0)),
            estimatedWrites=int(doc.get("estimatedWrites", 0)),
            apiRequests=int(doc.get("apiRequests", 0)),
            activeAgencies=int(doc.get("activeAgencies", 0)),
            storageBytesEstimate=int(doc.get("storageBytesEstimate", 0)),
            hasData=True,
        )

    def get_settings(self) -> dict[str, Any]:
        return self.platform.get_settings()

    def update_settings(self, fields: dict[str, Any], *, actor_uid: str) -> dict[str, Any]:
        return self.platform.update_settings(fields, actor_uid=actor_uid)

    def list_audit(self, *, cursor: str | None, limit: int, action: str | None) -> dict[str, Any]:
        items, next_cursor = self.audit.list_platform(cursor=cursor, limit=limit, action=action)
        return {"items": items, "nextCursor": next_cursor}

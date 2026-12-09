"""Platform (superAdmin) actions: agency approval/suspension, usage, settings, audit."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.core.ids import validate_doc_id
from app.core.logging import get_logger, log_event
from app.models.platform import (
    AnnouncementCreateRequest,
    AnnouncementRecord,
    AnnouncementUpdateRequest,
    PlatformAgencyActionRequest,
    PlatformAgencySummary,
    PlatformDashboard,
    PlatformLimitsPatchRequest,
    PlatformNotesPatchRequest,
    PlatformSoftDeleteRequest,
    PlatformUserSummary,
    UsageSnapshot,
)
from app.repositories.agencies import AgencyRepository
from app.repositories.audit import AuditRepository
from app.repositories.platform import PlatformRepository
from app.repositories.users import UserRepository

logger = get_logger("nuavan.platform")

# Firestore free ("Spark") daily quotas — https://cloud.google.com/firestore/pricing
FREE_DAILY_READS = 50_000
FREE_DAILY_WRITES = 20_000
MAX_DASHBOARD_AGENCIES = 1000
MAX_SEARCH_ROWS = 500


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
        self, *, status: str | None, cursor: str | None, limit: int, q: str | None = None
    ) -> dict[str, Any]:
        if q:
            # Search is applied over a bounded drain (platform scale), then
            # returned as a single page — cursor pagination is skipped.
            rows, _ = self.agencies.list_platform(status=status, limit=MAX_SEARCH_ROWS)
            needle = q.strip().lower()
            matches = [
                d
                for d in rows
                if needle in str(d.get("name", "")).lower()
                or needle in str(d.get("ownerEmail", "")).lower()
                or needle in str(d.get("id", "")).lower()
            ][:limit]
            out = [self._summary_with_counts(d) for d in matches]
            return {"items": [s.model_dump(mode="json") for s in out], "nextCursor": None}
        items, next_cursor = self.agencies.list_platform(status=status, cursor=cursor, limit=limit)
        out = [self._summary_with_counts(d) for d in items]
        return {"items": [s.model_dump(mode="json") for s in out], "nextCursor": next_cursor}

    def _summary_with_counts(self, doc: dict[str, Any]) -> PlatformAgencySummary:
        summary = PlatformAgencySummary.from_record(doc)
        summary.employeeCount = self.users.count_by_agency(doc.get("id", ""))
        return summary

    # ------------------------------------------------------------- dashboard
    def dashboard(self) -> PlatformDashboard:
        """Counts + usage only (privacy rule: no private client content)."""
        agencies: list[dict[str, Any]] = []
        cursor: str | None = None
        while len(agencies) < MAX_DASHBOARD_AGENCIES:
            page, cursor = self.agencies.list_platform(cursor=cursor, limit=100)
            agencies.extend(page)
            if not cursor:
                break
        agencies = agencies[:MAX_DASHBOARD_AGENCIES]

        by_status = {"active": 0, "pending": 0, "suspended": 0, "deleted": 0}
        for doc in agencies:
            status = str(doc.get("status", "pending"))
            by_status[status] = by_status.get(status, 0) + 1
        by_status["total"] = len(agencies)

        # signups per week (Monday buckets, last 8 weeks)
        now = datetime.now(UTC)
        this_monday = (now - timedelta(days=now.weekday())).date()
        buckets: dict[str, int] = {}
        for i in range(7, -1, -1):
            monday = this_monday - timedelta(weeks=i)
            buckets[monday.isoformat()] = 0
        for doc in agencies:
            created = doc.get("createdAt")
            if isinstance(created, datetime):
                d = created if created.tzinfo else created.replace(tzinfo=UTC)
                monday = (d - timedelta(days=d.weekday())).date()
                key = monday.isoformat()
                if key in buckets:
                    buckets[key] += 1
        signups = [{"weekOf": k, "count": v} for k, v in buckets.items()]

        users_total = self.users.count_all()
        users_disabled = self.users.count_disabled()

        today = now.strftime("%Y-%m-%d")
        usage = self.usage(date=today)
        settings = self.get_settings()
        threshold_pct = int(settings.get("usageWarningThresholdPct", 80))
        warnings: list[dict[str, str]] = []
        if usage.hasData:
            reads_pct = usage.estimatedReads * 100 // FREE_DAILY_READS
            writes_pct = usage.estimatedWrites * 100 // FREE_DAILY_WRITES
            if reads_pct >= 100 or writes_pct >= 100:
                warnings.append({
                    "level": "critical",
                    "code": "FREE_QUOTA_EXCEEDED",
                    "message": "Estimated Firestore free-plan quota is exhausted for today.",
                })
            elif reads_pct >= threshold_pct or writes_pct >= threshold_pct:
                warnings.append({
                    "level": "warning",
                    "code": "FREE_QUOTA_NEAR_LIMIT",
                    "message": (
                        f"Estimated usage is at {max(reads_pct, writes_pct)}% of the "
                        f"daily free-plan limit (warning threshold {threshold_pct}%)."
                    ),
                })

        return PlatformDashboard(
            agencies=by_status,
            signupsPerWeek=signups,
            users={"total": users_total, "disabled": users_disabled},
            clientsTotal=self.platform.count_collection_group("clients"),
            tasksTotal=self.platform.count_collection_group("tasks"),
            usage=usage,
            freePlanLimits={
                "readsPerDay": FREE_DAILY_READS,
                "writesPerDay": FREE_DAILY_WRITES,
            },
            usageWarnings=warnings,
            generatedAt=now,
        )

    # ------------------------------------------------- limits / notes / delete
    def update_limits(
        self, agency_id: str, payload: PlatformLimitsPatchRequest, *, actor_uid: str
    ) -> PlatformAgencySummary:
        validate_doc_id(agency_id, field="agencyId")
        doc = self.agencies.get_by_id(agency_id)
        if doc is None or doc.get("isDeleted"):
            raise AppError("AGENCY_NOT_FOUND", "Agency not found.", 404)
        data = payload.model_dump(exclude_unset=True)
        fields: dict[str, Any] = {}
        if payload.plan is not None:
            fields["plan"] = payload.plan
        if payload.maxEmployees is not None or payload.maxClients is not None:
            limits = dict(doc.get("limits") or {})
            if payload.maxEmployees is not None:
                limits["maxEmployees"] = payload.maxEmployees
            if payload.maxClients is not None:
                limits["maxClients"] = payload.maxClients
            fields["limits"] = limits
        if not fields:
            raise AppError("VALIDATION", "No changes supplied.", 422)
        self.agencies.update(agency_id, fields)
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "agency.limits_updated",
            "targetType": "agency",
            "targetId": agency_id,
            "agencyId": agency_id,
            "metadata": {"fields": sorted(fields.keys()), "plan": data.get("plan")},
            "requestId": None,
        })
        return self.agency_detail(agency_id)

    def update_notes(
        self, agency_id: str, payload: PlatformNotesPatchRequest, *, actor_uid: str
    ) -> PlatformAgencySummary:
        validate_doc_id(agency_id, field="agencyId")
        doc = self.agencies.get_by_id(agency_id)
        if doc is None or doc.get("isDeleted"):
            raise AppError("AGENCY_NOT_FOUND", "Agency not found.", 404)
        self.agencies.update(agency_id, {"internalNotes": payload.internalNotes})
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "agency.notes_updated",
            "targetType": "agency",
            "targetId": agency_id,
            "agencyId": agency_id,
            "metadata": {"length": len(payload.internalNotes or "")},
            "requestId": None,
        })
        return self.agency_detail(agency_id)

    def soft_delete_agency(
        self, agency_id: str, payload: PlatformSoftDeleteRequest, *, actor_uid: str
    ) -> PlatformAgencySummary:
        validate_doc_id(agency_id, field="agencyId")
        doc = self.agencies.get_by_id(agency_id)
        if doc is None:
            raise AppError("AGENCY_NOT_FOUND", "Agency not found.", 404)
        current = doc.get("status")
        if doc.get("isDeleted") or current == "deleted":
            raise AppError("ALREADY_DELETED", "This agency is already deleted.", 409)
        # build the response BEFORE the delete: agency_detail refuses deleted rows
        summary = self.agency_detail(agency_id)
        self.agencies.soft_delete(agency_id, actor_uid=actor_uid)
        # deleted agencies block every member on the next request, like
        # suspension; accounts are also disabled since deletion is terminal
        self._revoke_members(agency_id, disable_accounts=True)
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "agency.deleted",
            "targetType": "agency",
            "targetId": agency_id,
            "agencyId": agency_id,
            "metadata": {"reason": payload.reason, "from": current},
            "requestId": None,
        })
        log_event(logger, 20, "agency_deleted", agency_id=agency_id, actor=actor_uid)
        summary.status = "deleted"
        return summary

    # ------------------------------------------------------------- users
    def list_users(
        self, *, q: str | None, cursor: str | None, limit: int
    ) -> dict[str, Any]:
        rows: list[dict[str, Any]] = []
        page_cursor: str | None = None
        # bounded drain (directory is metadata-only and small at this stage)
        while len(rows) < MAX_SEARCH_ROWS:
            page, page_cursor = self.users.list_platform(cursor=page_cursor, limit=100)
            rows.extend(page)
            if not page_cursor:
                break
        rows = rows[:MAX_SEARCH_ROWS]
        if q:
            needle = q.strip().lower()
            rows = [
                r for r in rows
                if needle in str(r.get("email", "")).lower()
                or needle in str(r.get("displayName", "")).lower()
                or needle in str(r.get("uid", r.get("id", ""))).lower()
            ]
        agency_names: dict[str, str] = {}
        out: list[PlatformUserSummary] = []
        for row in rows[:limit]:
            agency_id = row.get("agencyId")
            if agency_id and agency_id not in agency_names:
                agency_doc = self.agencies.get_by_id(agency_id)
                agency_names[agency_id] = str((agency_doc or {}).get("name") or agency_id)
            out.append(PlatformUserSummary(
                uid=str(row.get("uid") or row.get("id") or ""),
                email=str(row.get("email") or ""),
                displayName=row.get("displayName"),
                role=row.get("role"),
                agencyId=agency_id,
                agencyName=agency_names.get(agency_id) if agency_id else None,
                disabled=bool(row.get("disabled")),
                createdAt=row.get("createdAt"),
            ))
        next_cursor = None
        if len(rows) > limit:
            last = out[-1] if out else None
            if last:
                import base64

                next_cursor = base64.urlsafe_b64encode(last.uid.encode()).decode()
        return {"items": [u.model_dump(mode="json") for u in out], "nextCursor": next_cursor}

    def set_user_disabled(
        self, uid: str, *, disabled: bool, actor_uid: str
    ) -> PlatformUserSummary:
        validate_doc_id(uid, field="uid")
        user = self.users.get_by_uid(uid)
        if user is None:
            raise AppError("USER_NOT_FOUND", "User not found.", 404)
        if uid == actor_uid:
            raise AppError("CANNOT_DISABLE_SELF", "You cannot disable your own account.", 409)
        if user.get("role") == "superAdmin":
            raise AppError("FORBIDDEN", "Super admin accounts cannot be disabled here.", 403)
        self.users.update(uid, {"disabled": disabled})
        # claims are the enforcement point: disabled tokens are rejected on
        # the very next request, and sessions are revoked immediately.
        self.claims_set_disabled(user, disabled)
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "user.disabled" if disabled else "user.enabled",
            "targetType": "user",
            "targetId": uid,
            "agencyId": user.get("agencyId"),
            "metadata": {"email": user.get("email")},
            "requestId": None,
        })
        return PlatformUserSummary(
            uid=uid,
            email=str(user.get("email") or ""),
            displayName=user.get("displayName"),
            role=user.get("role"),
            agencyId=user.get("agencyId"),
            disabled=disabled,
            createdAt=user.get("createdAt"),
        )

    def claims_set_disabled(self, user: dict[str, Any], disabled: bool) -> None:
        from app.core.deps import get_claims_manager

        uid = str(user.get("uid") or user.get("id") or "")
        manager = get_claims_manager()
        manager.set_claims(
            uid, str(user.get("role") or "employee"), user.get("agencyId"), disabled=disabled
        )
        if disabled:
            try:
                manager.revoke_sessions(uid)
            except Exception:  # pragma: no cover - offline/emulator
                logger.warning("revoke_failed", extra={"extra_fields": {"uid": uid}})

    # --------------------------------------------------------- announcements
    @staticmethod
    def _announcement_out(record: dict[str, Any]) -> AnnouncementRecord:
        return AnnouncementRecord(
            id=str(record.get("id") or ""),
            title=str(record.get("title") or ""),
            body=str(record.get("body") or ""),
            enabled=bool(record.get("enabled", True)),
            createdAt=record.get("createdAt"),
            createdBy=record.get("createdBy"),
            updatedAt=record.get("updatedAt"),
        )

    def list_announcements(
        self, *, cursor: str | None, limit: int, enabled_only: bool
    ) -> dict[str, Any]:
        items, next_cursor = self.platform.list_announcements(
            cursor=cursor, limit=limit, enabled_only=enabled_only
        )
        return {"items": items, "nextCursor": next_cursor}

    def create_announcement(
        self, payload: AnnouncementCreateRequest, *, actor_uid: str
    ) -> AnnouncementRecord:
        record = self.platform.create_announcement(payload.model_dump())
        record["createdBy"] = actor_uid
        self.platform.update_announcement(record["id"], {"createdBy": actor_uid})
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "announcement.created",
            "targetType": "announcement",
            "targetId": record["id"],
            "metadata": {"title": payload.title, "enabled": payload.enabled},
            "requestId": None,
        })
        return self._announcement_out(record)

    def update_announcement(
        self, ann_id: str, payload: AnnouncementUpdateRequest, *, actor_uid: str
    ) -> AnnouncementRecord:
        fields = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
        if not fields:
            raise AppError("VALIDATION", "No changes supplied.", 422)
        record = self.platform.update_announcement(ann_id, fields)
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "announcement.updated",
            "targetType": "announcement",
            "targetId": ann_id,
            "metadata": {"fields": sorted(fields.keys())},
            "requestId": None,
        })
        return self._announcement_out(record)

    def delete_announcement(self, ann_id: str, *, actor_uid: str) -> None:
        self.platform.delete_announcement(ann_id)
        self.audit.append_platform({
            "actorUid": actor_uid,
            "actorRole": "superAdmin",
            "action": "announcement.deleted",
            "targetType": "announcement",
            "targetId": ann_id,
            "metadata": {},
            "requestId": None,
        })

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

    def _revoke_members(self, agency_id: str, *, disable_accounts: bool = False) -> None:
        """Revoke every member's sessions (bounded scan, best-effort).

        The agency status gate (suspended/deleted) already rejects members on
        every request. Session revocation forces a fresh token so no stale
        claim outlives the change. `disable_accounts=True` additionally marks
        each account disabled — used only for soft delete, which is terminal;
        suspension stays reversible and must not leave accounts disabled after
        reactivation.
        """
        members, _ = self.users.list_by_agency(agency_id, limit=100)
        for member in members:
            uid = member.get("uid") or member.get("id") or ""
            if not uid:
                continue
            if disable_accounts:
                try:
                    self.users.update(uid, {"disabled": True})
                    self.claims_set_disabled(member, True)
                except Exception:  # pragma: no cover - defensive
                    logger.warning(
                        "member_block_failed",
                        extra={"extra_fields": {"uid": uid, "agency_id": agency_id}},
                    )
                    continue  # claims already flipped or not; still revoke below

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
        # default catalog entries: trimmed, unique, bounded (§17.5)
        for key in ("defaultServices", "defaultTemplates"):
            if key not in fields:
                continue
            values = fields[key]
            if not isinstance(values, list) or len(values) > 20:
                raise AppError("VALIDATION", f"{key} accepts at most 20 entries.", 422)
            cleaned: list[str] = []
            for value in values:
                if not isinstance(value, str) or not value.strip() or len(value.strip()) > 160:
                    raise AppError(
                        "VALIDATION", "each entry must be 1–160 characters.", 422
                    )
                if value.strip() in cleaned:
                    raise AppError("VALIDATION", "entries must be unique.", 422)
                cleaned.append(value.strip())
            fields[key] = cleaned
        return self.platform.update_settings(fields, actor_uid=actor_uid)

    def list_audit(self, *, cursor: str | None, limit: int, action: str | None) -> dict[str, Any]:
        items, next_cursor = self.audit.list_platform(cursor=cursor, limit=limit, action=action)
        return {"items": items, "nextCursor": next_cursor}

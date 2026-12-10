"""Platform (superAdmin) endpoints. Privacy rule: counts + metadata only —
no agency private client content is exposed here."""

from __future__ import annotations

from datetime import UTC, datetime
from datetime import date as date_cls

from fastapi import APIRouter, Depends, Query, Request

from app.core.deps import (
    RequestContext,
    get_mfa_service,
    get_platform_service,
    require_platform_admin,
)
from app.models.platform import (
    AnnouncementCreateRequest,
    AnnouncementRecord,
    AnnouncementUpdateRequest,
    PlatformAgencyActionRequest,
    PlatformAgencySummary,
    PlatformDashboard,
    PlatformLimitsPatchRequest,
    PlatformNotesPatchRequest,
    PlatformSettingsPatchRequest,
    PlatformSoftDeleteRequest,
    PlatformUserDisableRequest,
    PlatformUserSummary,
    UsageSnapshot,
)

router = APIRouter(prefix="/platform", tags=["platform"])


def platform_ctx(ctx: RequestContext = Depends(require_platform_admin)) -> RequestContext:
    """superAdmin + fresh TOTP (required for superAdmin accounts)."""
    get_mfa_service().assert_fresh(ctx.user)
    return ctx


@router.get("/agencies")
def list_agencies(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
    status: str | None = Query(default=None, pattern="^(pending|active|suspended|deleted)$"),
    q: str | None = Query(default=None, max_length=120),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    return service.list_agencies(status=status, cursor=cursor, limit=limit, q=q)


@router.get("/agencies/{agencyId}", response_model=PlatformAgencySummary)
def agency_detail(
    agencyId: str,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.agency_detail(agencyId)


@router.post("/agencies/{agencyId}/approve", response_model=PlatformAgencySummary)
def approve_agency(
    agencyId: str,
    payload: PlatformAgencyActionRequest | None = None,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.set_status(
        agencyId,
        action="approve",
        payload=payload or PlatformAgencyActionRequest(),
        actor_uid=ctx.uid,
    )


@router.post("/agencies/{agencyId}/suspend", response_model=PlatformAgencySummary)
def suspend_agency(
    agencyId: str,
    payload: PlatformAgencyActionRequest | None = None,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.set_status(
        agencyId,
        action="suspend",
        payload=payload or PlatformAgencyActionRequest(),
        actor_uid=ctx.uid,
    )


@router.post("/agencies/{agencyId}/reactivate", response_model=PlatformAgencySummary)
def reactivate_agency(
    agencyId: str,
    payload: PlatformAgencyActionRequest | None = None,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.set_status(
        agencyId,
        action="reactivate",
        payload=payload or PlatformAgencyActionRequest(),
        actor_uid=ctx.uid,
    )


@router.get("/usage", response_model=UsageSnapshot)
def usage(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
    date: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
):
    target = date or datetime.now(UTC).strftime("%Y-%m-%d")
    try:
        date_cls.fromisoformat(target)
    except ValueError:
        target = datetime.now(UTC).strftime("%Y-%m-%d")
    return service.usage(date=target)


@router.get("/settings")
def get_settings_endpoint(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.get_settings()


@router.patch("/settings")
def patch_settings(
    payload: PlatformSettingsPatchRequest,
    request: Request,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    fields = {k: v for k, v in payload.model_dump(exclude_unset=True).items() if v is not None}
    return service.update_settings(fields, actor_uid=ctx.uid)


@router.get("/dashboard", response_model=PlatformDashboard)
def dashboard(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    """Counts + usage indicators only (privacy rule: no client content)."""
    return service.dashboard()


@router.patch("/agencies/{agencyId}/limits", response_model=PlatformAgencySummary)
def update_limits(
    agencyId: str,
    payload: PlatformLimitsPatchRequest,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.update_limits(agencyId, payload, actor_uid=ctx.uid)


@router.patch("/agencies/{agencyId}/notes", response_model=PlatformAgencySummary)
def update_notes(
    agencyId: str,
    payload: PlatformNotesPatchRequest,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.update_notes(agencyId, payload, actor_uid=ctx.uid)


@router.post("/agencies/{agencyId}/delete", response_model=PlatformAgencySummary)
def soft_delete(
    agencyId: str,
    payload: PlatformSoftDeleteRequest | None = None,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    """Soft delete: status→deleted, members blocked immediately, audited."""
    return service.soft_delete_agency(
        agencyId, payload or PlatformSoftDeleteRequest(), actor_uid=ctx.uid
    )


@router.get("/users")
def list_users(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
    q: str | None = Query(default=None, max_length=120),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    return service.list_users(q=q, cursor=cursor, limit=limit)


@router.post("/users/{uid}/disable", response_model=PlatformUserSummary)
def disable_user(
    uid: str,
    payload: PlatformUserDisableRequest,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.set_user_disabled(uid, disabled=payload.disabled, actor_uid=ctx.uid)


@router.get("/announcements")
def list_announcements(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    return service.list_announcements(cursor=cursor, limit=limit, enabled_only=False)


@router.post("/announcements", status_code=201, response_model=AnnouncementRecord)
def create_announcement(
    payload: AnnouncementCreateRequest,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.create_announcement(payload, actor_uid=ctx.uid)


@router.patch("/announcements/{annId}", response_model=AnnouncementRecord)
def update_announcement(
    annId: str,
    payload: AnnouncementUpdateRequest,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    return service.update_announcement(annId, payload, actor_uid=ctx.uid)


@router.delete("/announcements/{annId}", status_code=204)
def delete_announcement(
    annId: str,
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
):
    service.delete_announcement(annId, actor_uid=ctx.uid)
    return None


@router.get("/audit-logs")
def audit_logs(
    ctx: RequestContext = Depends(platform_ctx),
    service=Depends(get_platform_service),
    action: str | None = Query(default=None, max_length=80),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    return service.list_audit(cursor=cursor, limit=limit, action=action)

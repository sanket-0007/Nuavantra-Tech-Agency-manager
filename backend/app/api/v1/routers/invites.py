"""Employee invites: create / list / revoke (tokens hashed, single use, 7-day expiry)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_invite_service,
    require_permission,
)
from app.core.permissions import Permission
from app.core.rate_limit import auth_rate_limit, rate_limit
from app.models.invite import CreateInviteRequest, InviteCreatedResponse

router = APIRouter(prefix="/invites", tags=["invites"])


@router.post(
    "",
    response_model=InviteCreatedResponse,
    status_code=201,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def create_invite(
    payload: CreateInviteRequest,
    request: Request,
    ctx: RequestContext = Depends(require_permission(Permission.EMPLOYEES_INVITE)),
    service=Depends(get_invite_service),
):
    return service.create(
        agency_id=agency_scope(ctx),
        actor_uid=ctx.uid,
        actor_role=ctx.role,
        payload=payload,
    )


@router.get("")
def list_invites(
    ctx: RequestContext = Depends(require_permission(Permission.EMPLOYEES_INVITE)),
    service=Depends(get_invite_service),
    status: str | None = Query(default=None, pattern="^(pending|used|revoked|expired)$"),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    return service.list(agency_id=agency_scope(ctx), status=status, cursor=cursor, limit=limit)


@router.delete("/{inviteId}")
def revoke_invite(
    inviteId: str,
    ctx: RequestContext = Depends(require_permission(Permission.EMPLOYEES_INVITE)),
    service=Depends(get_invite_service),
):
    return service.revoke(
        agency_id=agency_scope(ctx),
        invite_id=inviteId,
        actor_uid=ctx.uid,
        actor_role=ctx.role,
    )

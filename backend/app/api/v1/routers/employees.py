"""Employee management: list / get / update (role, permissions, status) inside own agency."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request

from app.api.v1.routers.tasks import get_task_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_claims_manager,
    get_user_repository,
    require_permission,
    require_role,
)
from app.core.errors import AppError
from app.core.ids import validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import auth_rate_limit, rate_limit
from app.models.user import EmployeePatchRequest, EmployeeSummary

router = APIRouter(prefix="/employees", tags=["employees"])


@router.get("")
def list_employees(
    ctx: RequestContext = Depends(require_permission(Permission.EMPLOYEES_READ)),
    users=Depends(get_user_repository),
    tasks=Depends(get_task_repository),
    cursor: str | None = Query(default=None, max_length=512),
    limit: int = Query(default=25, ge=1, le=100),
):
    """Agency roster with workload (live open tasks) + effective permissions."""
    from app.core.permissions import effective_permissions

    scope = agency_scope(ctx)
    items, next_cursor = users.list_by_agency(scope, cursor=cursor, limit=limit)

    out = []
    for record in items:
        summary = EmployeeSummary.from_record(record).model_dump(mode="json")
        uid = summary["uid"]
        # workload: open tasks assigned right now (bounded per-employee count)
        summary["activeTasks"] = tasks.count_by_assignee(scope, uid)
        summary["effectivePermissions"] = sorted(
            p.value for p in effective_permissions(
                summary["role"], summary.get("permissions") or {}
            )
        )
        out.append(summary)
    return {"items": out, "nextCursor": next_cursor}


@router.get("/{uid}")
def get_employee(
    uid: str,
    ctx: RequestContext = Depends(require_permission(Permission.EMPLOYEES_READ)),
    users=Depends(get_user_repository),
):
    validate_doc_id(uid, field="uid")
    doc = users.get_by_uid(uid)
    if doc is None or doc.get("agencyId") != agency_scope(ctx):
        raise AppError("EMPLOYEE_NOT_FOUND", "Employee not found.", 404)
    return EmployeeSummary.from_record(doc)


@router.patch(
    "/{uid}",
    response_model=EmployeeSummary,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def update_employee(
    uid: str,
    payload: EmployeePatchRequest,
    request: Request,
    ctx: RequestContext = Depends(require_role("agencyAdmin")),  # owner-only role changes
    users=Depends(get_user_repository),
    audit=Depends(get_audit_repository),
):
    """Owner edits an employee in the SAME agency. Role/status changes update
    custom claims and revoke sessions immediately."""
    claims = get_claims_manager()
    agency_id = agency_scope(ctx)
    validate_doc_id(uid, field="uid")

    target = users.get_by_uid(uid)
    if target is None or target.get("agencyId") != agency_id:
        raise AppError("EMPLOYEE_NOT_FOUND", "Employee not found.", 404)
    if target.get("role") not in ("employee", "agencyAdmin"):
        raise AppError("FORBIDDEN", "You do not have access to this resource.", 403)
    if uid == ctx.uid and payload.role is not None and payload.role != ctx.role:
        raise AppError("CANNOT_CHANGE_OWN_ROLE", "You cannot change your own role.", 409)

    fields: dict = {}
    if payload.jobTitle is not None:
        fields["jobTitle"] = payload.jobTitle
    if payload.role is not None:
        fields["role"] = payload.role
    if payload.status is not None:
        fields["status"] = payload.status
    if payload.permissions is not None:
        fields["permissions"] = payload.permissions
    if payload.costRateHourly is not None:
        fields["costRateHourly"] = payload.costRateHourly
    if payload.assignedClientIds is not None:
        for cid in payload.assignedClientIds:
            validate_doc_id(cid, field="assignedClientIds")
        fields["assignedClientIds"] = payload.assignedClientIds
    if not fields:
        return EmployeeSummary.from_record(target)

    users.update(uid, fields)

    if "role" in fields or "status" in fields:
        new_role = fields.get("role", target.get("role", "employee"))
        new_status = fields.get("status", target.get("status", "active"))
        claims.set_claims(uid, new_role, agency_id, disabled=(new_status == "disabled"))
        claims.revoke_sessions(uid)

    audit.append_activity(
        agency_id,
        {
            "actorUid": ctx.uid,
            "actorRole": ctx.role,
            "action": "employee.updated",
            "targetType": "user",
            "targetId": uid,
            "metadata": {"fields": sorted(fields.keys())},
        },
    )
    return EmployeeSummary.from_record(users.get_by_uid(uid) or {**target, **fields})

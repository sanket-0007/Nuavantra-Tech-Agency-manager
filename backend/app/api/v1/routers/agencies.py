"""Own-agency endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_agency_repository,
    get_audit_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.core.urls import validate_safe_url
from app.models.agency import AgencyPatchRequest, AgencySummary

router = APIRouter(prefix="/agencies", tags=["agencies"])


def _clean_custom_statuses(values: list[str]) -> list[str]:
    """Normalize owner-defined client statuses (§17.4).

    Max 10 entries, 1–32 chars each, unique after trimming.
    """
    cleaned: list[str] = []
    for raw in values:
        value = raw.strip()
        if not value or len(value) > 32:
            raise AppError("VALIDATION", "each custom status must be 1–32 characters", 422)
        if value.lower() in {c.lower() for c in cleaned}:
            raise AppError("VALIDATION", "custom statuses must be unique", 422)
        cleaned.append(value)
    return cleaned


def _summary(doc: dict) -> AgencySummary:
    return AgencySummary.from_record(doc)


@router.get("/me", response_model=AgencySummary)
def get_my_agency(
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_READ)),
    agencies=Depends(get_agency_repository),
):
    doc = agencies.get_by_id(agency_scope(ctx))
    assert doc is not None
    return _summary(doc)


@router.patch("/me", response_model=AgencySummary)
def patch_my_agency(
    payload: AgencyPatchRequest,
    ctx: RequestContext = Depends(require_permission(Permission.SETTINGS_WRITE)),
    agencies=Depends(get_agency_repository),
    audit=Depends(get_audit_repository),
):
    agency_id = agency_scope(ctx)
    doc = agencies.get_by_id(agency_id)
    assert doc is not None

    data = payload.model_dump(exclude_unset=True)
    fields: dict = {}
    if data.get("name"):
        fields["name"] = data["name"]
    if "website" in data:
        fields["website"] = (
            validate_safe_url(data["website"], field="website") if data["website"] else None
        )
    if "logoUrl" in data:
        fields["logoUrl"] = (
            validate_safe_url(data["logoUrl"], field="logoUrl") if data["logoUrl"] else None
        )
    if "contactEmail" in data:
        fields["contactEmail"] = data["contactEmail"]
    if data.get("customStatuses") is not None:
        fields["customStatuses"] = _clean_custom_statuses(data["customStatuses"])

    if fields:
        agencies.update(agency_id, fields)
        audit.append_activity(
            agency_id,
            {
                "actorUid": ctx.uid,
                "actorRole": ctx.role,
                "action": "agency.updated",
                "targetType": "agency",
                "targetId": agency_id,
                "metadata": {"fields": sorted(fields.keys())},
            },
        )
    return _summary(agencies.get_by_id(agency_id) or doc)


@router.post("/me/deletion-request", status_code=201)
def request_agency_deletion(
    payload: dict,
    ctx: RequestContext = Depends(require_permission(Permission.SETTINGS_WRITE)),
    agencies=Depends(get_agency_repository),
    audit=Depends(get_audit_repository),
    _rl: None = Depends(rate_limit("3/hour")),
):
    """Deletion REQUEST (§17.5): recorded for platform review, nothing is
    destroyed here. The owner must retype the agency name to confirm."""
    agency_id = agency_scope(ctx)
    doc = agencies.get_by_id(agency_id)
    assert doc is not None
    confirm = str(payload.get("confirmName", "")).strip()
    if confirm != doc.get("name"):
        raise AppError("VALIDATION", "Type the exact agency name to confirm.", 422)
    if doc.get("deletionRequestedAt"):
        raise AppError("ALREADY_REQUESTED", "A deletion request is already pending.", 409)
    now = datetime.now(UTC)
    agencies.update(
        agency_id,
        {"deletionRequestedAt": now, "deletionRequestedBy": ctx.uid},
    )
    audit.append_activity(
        agency_id,
        {
            "actorUid": ctx.uid,
            "actorRole": ctx.role,
            "action": "agency.deletion_requested",
            "targetType": "agency",
            "targetId": agency_id,
            "metadata": {"requestedAt": now.isoformat()},
        },
    )
    return {"status": "pending", "requestedAt": now.isoformat()}


@router.delete("/me/deletion-request")
def cancel_agency_deletion(
    ctx: RequestContext = Depends(require_permission(Permission.SETTINGS_WRITE)),
    agencies=Depends(get_agency_repository),
    audit=Depends(get_audit_repository),
):
    """Withdraw a pending deletion request."""
    agency_id = agency_scope(ctx)
    doc = agencies.get_by_id(agency_id)
    assert doc is not None
    if not doc.get("deletionRequestedAt"):
        raise AppError("NOT_FOUND", "No deletion request is pending.", 404)
    agencies.update(
        agency_id, {"deletionRequestedAt": None, "deletionRequestedBy": None}
    )
    audit.append_activity(
        agency_id,
        {
            "actorUid": ctx.uid,
            "actorRole": ctx.role,
            "action": "agency.deletion_request_cancelled",
            "targetType": "agency",
            "targetId": agency_id,
        },
    )
    return {"status": "cancelled"}

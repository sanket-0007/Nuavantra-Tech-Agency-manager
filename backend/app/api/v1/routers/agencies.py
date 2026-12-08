"""Own-agency endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_agency_repository,
    get_audit_repository,
    require_permission,
)
from app.core.permissions import Permission
from app.core.urls import validate_safe_url
from app.models.agency import AgencyPatchRequest, AgencySummary

router = APIRouter(prefix="/agencies", tags=["agencies"])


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
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_UPDATE)),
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

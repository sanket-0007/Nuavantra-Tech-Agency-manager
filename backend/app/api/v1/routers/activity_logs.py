"""Activity log viewer API — owner browses the agency's append-only trail.

GET /activity-logs — newest-first, cursor-paginated, filterable by action
and actor. agencyAdmin only (require_role): employees never see the audit
trail (privacy rule, §17.6).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    require_role,
)

router = APIRouter(tags=["activity"])


@router.get("/activity-logs")
def list_activity_logs(
    action: Annotated[str | None, Query(max_length=64)] = None,
    actor_uid: Annotated[str | None, Query(alias="actorUid", max_length=128)] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ctx: RequestContext = Depends(require_role("agencyAdmin")),
    audit=Depends(get_audit_repository),
) -> dict[str, Any]:
    scope = agency_scope(ctx)
    items, next_cursor = audit.list_activity(
        scope, cursor=cursor, limit=limit, action=action, actor_uid=actor_uid
    )
    # serialize createdAt (datetime) for JSON
    out = []
    for e in items:
        row = dict(e)
        created = row.get("createdAt")
        if created is not None and hasattr(created, "isoformat"):
            row["createdAt"] = created.isoformat()
        out.append(row)
    return {"items": out, "nextCursor": next_cursor}


__all__ = ["router"]

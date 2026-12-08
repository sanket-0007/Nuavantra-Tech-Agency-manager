"""Presence API — employees set their own status; owners watch the live board.

Browser clients never write Firestore directly (rules deny it); these endpoints
are the only writers, and the owner board subscribes read-only via the SDK.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.core.deps import RequestContext, agency_scope, require_permission
from app.core.permissions import Permission
from app.repositories.presence import PresenceRepository

router = APIRouter(tags=["presence"])

# How long without an update before the UI should consider someone offline.
STALE_AFTER_SECONDS = 150


class PresenceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["working", "paused", "offline"]
    taskId: str | None = None


def get_presence_repository() -> PresenceRepository:
    return PresenceRepository()


@router.post("/presence")
def set_presence(
    payload: PresenceIn,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: PresenceRepository = Depends(get_presence_repository),
) -> dict:
    """Start / pause / stop — any agency member updates their own presence."""
    name = (ctx.user or {}).get("displayName") or ctx.verified.email
    record = repo.set_status(
        agency_scope(ctx),
        ctx.verified.uid,
        status=payload.status,
        display_name=name,
        task_id=payload.taskId,
    )
    updated = record.get("updatedAt")
    return {
        "uid": record["uid"],
        "status": record["status"],
        "updatedAt": updated.isoformat() if updated is not None else None,
        "staleAfterSeconds": STALE_AFTER_SECONDS,
    }


@router.get("/presence")
def list_presence(
    ctx: RequestContext = Depends(require_permission(Permission.PRESENCE_READ)),
    repo: PresenceRepository = Depends(get_presence_repository),
) -> dict:
    """Live team board for the owner (the browser then subscribes for realtime)."""
    rows = repo.list_agency(agency_scope(ctx))
    out = []
    for r in rows:
        updated = r.get("updatedAt")
        out.append(
            {
                **r,
                "updatedAt": updated.isoformat() if isinstance(updated, datetime) else updated,
            }
        )
    return {"items": out, "staleAfterSeconds": STALE_AFTER_SECONDS}

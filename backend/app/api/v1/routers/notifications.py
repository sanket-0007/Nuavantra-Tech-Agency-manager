"""Notifications API — recipient-scoped inbox with read state (brief §6).

Realtime delivery: the recipient's browser subscribes to their own docs via
the Firestore SDK (rules path #2); these endpoints cover list, counts and
marking read (rules deny client writes).
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.deps import RequestContext, agency_scope, require_permission
from app.core.permissions import Permission
from app.repositories.notifications import NotificationRepository

router = APIRouter(tags=["notifications"])


def get_notification_repository() -> NotificationRepository:
    return NotificationRepository()


@router.get("/notifications")
def list_notifications(
    ctx: RequestContext = Depends(require_permission(Permission.NOTIFICATIONS_READ)),
    repo: NotificationRepository = Depends(get_notification_repository),
    unread_only: Annotated[bool, Query(alias="unread")] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    scope = agency_scope(ctx)
    items = repo.list_for(scope, ctx.verified.uid, unread_only=unread_only, limit=limit)
    return {
        "items": [
            {
                **row,
                "createdAt": row["createdAt"].isoformat()
                if hasattr(row.get("createdAt"), "isoformat")
                else row.get("createdAt"),
            }
            for row in items
        ],
        "unread": repo.unread_count(scope, ctx.verified.uid),
    }


@router.post("/notifications/read-all", status_code=status.HTTP_200_OK)
def mark_all_read(
    ctx: RequestContext = Depends(require_permission(Permission.NOTIFICATIONS_READ)),
    repo: NotificationRepository = Depends(get_notification_repository),
) -> dict:
    count = repo.mark_all_read(agency_scope(ctx), ctx.verified.uid)
    return {"marked": count, "unread": 0}


@router.post("/notifications/{notification_id}/read")
def mark_read(
    notification_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.NOTIFICATIONS_READ)),
    repo: NotificationRepository = Depends(get_notification_repository),
) -> dict:
    scope = agency_scope(ctx)
    repo.mark_read(scope, ctx.verified.uid, notification_id)
    return {"id": notification_id, "read": True, "unread": repo.unread_count(scope, ctx.verified.uid)}


@router.delete(
    "/notifications/{notification_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_notification(
    notification_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.NOTIFICATIONS_READ)),
    repo: NotificationRepository = Depends(get_notification_repository),
) -> Response:
    scope = agency_scope(ctx)
    # reuse mark_read's existence/ownership check for consistent 404s
    repo.mark_read(scope, ctx.verified.uid, notification_id)
    ref = repo._col(scope).document(notification_id)  # noqa: SLF001 — same aggregate
    ref.delete()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router"]

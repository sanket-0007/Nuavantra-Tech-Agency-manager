"""Approvals API — client approval log, reminder copy, auto task advance (brief §17).

Employees never write approvals (approvals:write is owner-only by default);
reads are gated by approvals:read (owners hold it automatically).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.v1.routers.clients import get_client_repository
from app.api.v1.routers.notifications import get_notification_repository
from app.api.v1.routers.tasks import get_board_repository, get_task_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.ids import new_doc_id, validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.models.approval import (
    APPROVAL_CHANNELS,
    APPROVAL_RESPONSES,
    APPROVED_STATUS_KEY,
    APPROVED_STATUS_LABEL,
    RESPONDED,
)
from app.repositories.approvals import ApprovalRepository
from app.repositories.tasks import BoardRepository, TaskRepository

router = APIRouter(tags=["approvals"])
WRITE_LIMIT = "30/minute"


def get_approval_repository() -> ApprovalRepository:
    return ApprovalRepository()


class ApprovalCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    clientId: str = Field(min_length=1, max_length=128)
    taskId: str | None = None
    channel: str = "email"
    sentAt: str | None = None

    @field_validator("channel")
    @classmethod
    def _channel(cls, v: str) -> str:
        if v not in APPROVAL_CHANNELS:
            raise ValueError(f"channel must be one of {', '.join(APPROVAL_CHANNELS)}")
        return v

    @field_validator("sentAt")
    @classmethod
    def _sent(cls, v: str | None) -> str | None:
        if not v:
            return None
        datetime.fromisoformat(v.replace("Z", "+00:00"))
        return v


class ApprovalResponseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    response: str
    feedback: str = Field(default="", max_length=4000)

    @field_validator("response")
    @classmethod
    def _resp(cls, v: str) -> str:
        if v not in APPROVAL_RESPONSES or v == "pending":
            raise ValueError(
                f"response must be one of {', '.join(r for r in APPROVAL_RESPONSES if r != 'pending')}"
            )
        return v


def _out(a) -> dict:
    return {
        "id": a.id,
        "taskId": a.task_id,
        "clientId": a.client_id,
        "title": a.title,
        "channel": a.channel,
        "response": a.response,
        "feedback": a.feedback,
        "sentAt": a.sent_at.isoformat() if hasattr(a.sent_at, "isoformat") else a.sent_at,
        "respondedAt": a.responded_at.isoformat()
        if hasattr(a.responded_at, "isoformat")
        else a.responded_at,
        "createdBy": a.created_by,
        "createdAt": a.created_at.isoformat() if hasattr(a.created_at, "isoformat") else a.created_at,
        "daysWaiting": a.days_waiting,
        "turnaroundDays": a.turnaround_days,
    }


def _ensure_approved_status(board_repo: BoardRepository, scope: str) -> None:
    """Guarantee the 'Approved - Ready to Finalize' column exists (idempotent)."""
    board = board_repo.get(scope)
    if APPROVED_STATUS_KEY not in {s["key"] for s in board.statuses}:
        board.statuses.append(
            {
                "key": APPROVED_STATUS_KEY,
                "label": APPROVED_STATUS_LABEL,
                "color": "violet",
                "position": max((s.get("position", 0) for s in board.statuses), default=-1) + 1,
                "system": True,
            }
        )
        board_repo.save(scope, board)


def _reminder_text(a, client_name: str) -> str:
    """One-click copy-reminder built from the real record (no templates faked)."""
    return (
        f"Hi {client_name}, gentle nudge on “{a.title}” "
        f"(sent via {a.channel} {a.days_waiting} day(s) ago). "
        f"Could you approve it or share what needs changing? "
        f"Happy to jump on a quick call if easier — thank you!"
    )


# ------------------------------------------------------------------- routes


@router.get("/approvals")
def list_approvals(
    response_filter: Annotated[str | None, Query(alias="response")] = None,
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_READ)),
    repo: ApprovalRepository = Depends(get_approval_repository),
):
    if response_filter and response_filter not in APPROVAL_RESPONSES:
        raise AppError("INVALID_RESPONSE", "Unknown response filter.", 422)
    items, next_cursor = repo.list(
        agency_scope(ctx), response=response_filter, client_id=client_id,
        cursor=cursor, limit=limit,
    )
    return {"items": [_out(a) for a in items], "nextCursor": next_cursor}


@router.get("/approvals/stats")
def approval_stats(
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_READ)),
    repo: ApprovalRepository = Depends(get_approval_repository),
) -> dict:
    return repo.stats(agency_scope(ctx))


@router.post(
    "/approvals",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_approval(
    payload: ApprovalCreate,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_WRITE)),
    repo: ApprovalRepository = Depends(get_approval_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    if payload.taskId:
        validate_doc_id(payload.taskId, field="taskId")
    validate_doc_id(payload.clientId, field="clientId")
    approval_id = new_doc_id()
    sent_at = payload.sentAt or datetime.now(UTC).isoformat()
    created = repo.create(
        scope,
        {
            "title": payload.title.strip(),
            "clientId": payload.clientId,
            "taskId": payload.taskId,
            "channel": payload.channel,
            "sentAt": sent_at,
            "createdBy": ctx.verified.uid,
        },
        approval_id=approval_id,
    )
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "approval.logged", "targetType": "approval",
         "targetId": approval_id, "agencyId": scope,
         "metadata": {"clientId": payload.clientId, "channel": payload.channel}},
    )
    return _out(created)


@router.get("/approvals/{approval_id}")
def get_approval(
    approval_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_READ)),
    repo: ApprovalRepository = Depends(get_approval_repository),
) -> dict:
    return _out(repo.require(agency_scope(ctx), approval_id))


@router.get("/approvals/{approval_id}/reminder")
def reminder_message(
    approval_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_READ)),
    repo: ApprovalRepository = Depends(get_approval_repository),
    clients=Depends(get_client_repository),
) -> dict:
    """The exact copy-clipboard reminder text for this pending approval."""
    scope = agency_scope(ctx)
    a = repo.require(scope, approval_id)
    if a.response != "pending":
        raise AppError("ALREADY_RESPONDED", "This approval already has a response.", 409)
    client = clients.get(scope, a.client_id)
    client_name = client.name if client else "there"
    return {"id": a.id, "message": _reminder_text(a, client_name), "daysWaiting": a.days_waiting}


@router.patch(
    "/approvals/{approval_id}",
    dependencies=[
        Depends(require_permission(Permission.APPROVALS_WRITE)),
        Depends(rate_limit(WRITE_LIMIT)),
    ],
)
def respond_to_approval(
    approval_id: str,
    payload: ApprovalResponseIn,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_WRITE)),
    repo: ApprovalRepository = Depends(get_approval_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
    notifications=Depends(get_notification_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    existing = repo.require(scope, approval_id)
    if existing.response != "pending":
        raise AppError(
            "ALREADY_RESPONDED",
            "This approval already has a response — delete and re-log instead.",
            409,
        )
    now = datetime.now(UTC)
    updated = repo.update(
        scope, approval_id, {"response": payload.response, "feedback": payload.feedback.strip(),
                             "respondedAt": now}
    )

    moved_task = None
    if payload.response == "approved" and updated.task_id:
        # brief §17: auto-advance the task + notify the assignee
        _ensure_approved_status(board_repo, scope)
        task = task_repo.get(scope, updated.task_id)
        if task is not None and not task.is_deleted:
            moved_task = task_repo.move(
                scope, updated.task_id, status_key=APPROVED_STATUS_KEY,
                position=task.position, actor_uid=ctx.verified.uid,
            )
            if task.assignee_uid and task.assignee_uid != ctx.verified.uid:
                notifications.create(
                    scope,
                    recipient_id=task.assignee_uid,
                    type="approval.approved",
                    title=f"Client approved: {task.title}",
                    body=f"Ready to finalize · feedback: {updated.feedback[:120] or 'none'}",
                    link="/employee/tasks",
                    actor_uid=ctx.verified.uid,
                )

    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "approval.responded", "targetType": "approval",
         "targetId": approval_id, "agencyId": scope,
         "metadata": {"response": payload.response,
                      "taskMoved": bool(moved_task)}},
    )
    out = _out(updated)
    out["taskMovedTo"] = moved_task.status_key if moved_task else None
    return out


@router.delete(
    "/approvals/{approval_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_permission(Permission.APPROVALS_WRITE)),
        Depends(rate_limit(WRITE_LIMIT)),
    ],
)
def delete_approval(
    approval_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.APPROVALS_WRITE)),
    repo: ApprovalRepository = Depends(get_approval_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    repo.require(scope, approval_id)
    repo.delete(scope, approval_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "approval.deleted", "targetType": "approval",
         "targetId": approval_id, "agencyId": scope, "metadata": {}},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router", "RESPONDED"]

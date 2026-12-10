"""Tasks, Kanban board statuses, comments, checklists (brief §17).

Employees hold tasks:read + tasks:write by default — they can create, move,
assign and comment on their agency's work. Board *structure* (custom statuses)
is agencyAdmin-only (settings:write equivalent → CLIENTS_WRITE is too narrow,
so we gate on AGENCY_UPDATE which only admins hold by default).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v1.routers.notifications import get_notification_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_stats_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.ids import new_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.models.task import BoardConfig, Task
from app.repositories.base import server_now
from app.repositories.task_templates import TaskTemplateRepository
from app.repositories.tasks import BoardRepository, TaskRepository
from app.schemas.task import (
    BulkAssign,
    ChecklistReplace,
    CommentCreate,
    StatusCreate,
    StatusReorder,
    StatusUpdate,
    TaskAssign,
    TaskCreate,
    TaskFromTemplate,
    TaskMove,
    TaskUpdate,
    TemplateCreate,
    TemplateUpdate,
)

router = APIRouter(tags=["tasks"])

WRITE_LIMIT = "60/minute"


def get_task_repository() -> TaskRepository:
    return TaskRepository()


def get_board_repository() -> BoardRepository:
    return BoardRepository()


def get_template_repository() -> TaskTemplateRepository:
    return TaskTemplateRepository()


def _task_out(t: Task) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "statusKey": t.status_key,
        "position": t.position,
        "clientId": t.client_id,
        "serviceId": t.service_id,
        "assigneeUid": t.assignee_uid,
        "priority": t.priority,
        "dueDate": t.due_date,
        "labels": t.labels,
        "checklist": [c.to_record() for c in t.checklist],
        "version": t.version,
        "versions": t.versions[-10:],  # history capped in responses
        "createdBy": t.created_by,
        "createdAt": t.created_at,
        "updatedAt": t.updated_at,
        "completedAt": t.completed_at,
        "recurrence": t.recurrence,
        "parentTaskId": t.parent_task_id,
        "isDeleted": t.is_deleted,
        "checklistDone": sum(1 for c in t.checklist if c.done),
        "checklistTotal": len(t.checklist),
    }


def _board_out(board: BoardConfig) -> dict[str, Any]:
    return {
        "statuses": sorted(board.statuses, key=lambda s: s.get("position", 0)),
        "updatedAt": board.updated_at,
    }


def _ensure_status(board: BoardConfig, key: str) -> None:
    if key not in {s["key"] for s in board.statuses}:
        raise AppError("UNKNOWN_STATUS", f"Unknown board status '{key}'.", 422)


def _next_due_date(current: str | None, recurrence: str) -> str | None:
    """Bump an ISO date by the recurrence interval (calendar-aware for monthly)."""
    from datetime import date, timedelta

    try:
        base = date.fromisoformat(current) if current else date.today()
    except ValueError:
        base = date.today()
    if recurrence == "daily":
        return (base + timedelta(days=1)).isoformat()
    if recurrence == "weekly":
        return (base + timedelta(days=7)).isoformat()
    if recurrence == "monthly":
        month = base.month + 1
        year = base.year
        if month > 12:
            month, year = 1, year + 1
        day = min(base.day, 28)  # safe clamp
        return date(year, month, day).isoformat()
    return None


def _spawn_recurring(
    repo: TaskRepository,
    scope: str,
    finished,
    *,
    actor_uid: str,
) -> Task | None:
    """When a recurring task lands in Done, open the next occurrence."""
    if not finished.recurrence or finished.recurrence == "none":
        return None
    data = {
        "title": finished.title,
        "description": finished.description,
        "statusKey": "todo",
        "priority": finished.priority,
        "dueDate": _next_due_date(finished.due_date, finished.recurrence),
        "labels": list(finished.labels),
        "clientId": finished.client_id,
        "serviceId": finished.service_id,
        "assigneeUid": finished.assignee_uid,
        "createdBy": actor_uid,
        "recurrence": finished.recurrence,
        "parentTaskId": finished.id,
        "checklist": [c.to_record() for c in finished.checklist],
    }
    return repo.create(scope, data)


def _audit(audit_repo, ctx: RequestContext, *, action: str, target_id: str,
           changes: dict[str, tuple[object, object]]) -> None:
    audit_repo.append_activity(
        agency_scope(ctx),
        {
            "actorUid": ctx.verified.uid,
            "actorRole": ctx.verified.role,
            "action": action,
            "targetType": "task",
            "targetId": target_id,
            "agencyId": agency_scope(ctx),
            "metadata": {"changes": {k: str(v) for k, v in list(changes.items())[:8]}},
        },
    )


# ----------------------------------------------------------------- board


@router.get("/board")
def get_board(
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    board_repo: BoardRepository = Depends(get_board_repository),
) -> dict:
    return _board_out(board_repo.get(agency_scope(ctx)))


@router.post(
    "/board/statuses",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_status(
    payload: StatusCreate,
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_UPDATE)),
    board_repo: BoardRepository = Depends(get_board_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    if payload.key in {s["key"] for s in board.statuses}:
        raise AppError("STATUS_EXISTS", "That status key already exists.", 409)
    if len(board.statuses) >= 10:
        raise AppError("TOO_MANY_STATUSES", "A board can have at most 10 statuses.", 422)
    board.statuses.append(
        {
            "key": payload.key,
            "label": payload.label,
            "color": payload.color,
            "position": max((s.get("position", 0) for s in board.statuses), default=-1) + 1,
            "system": False,
        }
    )
    board_repo.save(scope, board)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "board.status_created", "targetType": "board", "targetId": payload.key,
         "agencyId": scope, "metadata": {"label": payload.label}},
    )
    return _board_out(board)


@router.patch("/board/statuses/{key}", dependencies=[Depends(rate_limit(WRITE_LIMIT))])
def update_status(
    key: str,
    payload: StatusUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_UPDATE)),
    board_repo: BoardRepository = Depends(get_board_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    target = next((s for s in board.statuses if s["key"] == key), None)
    if target is None:
        raise AppError("UNKNOWN_STATUS", f"Unknown board status '{key}'.", 404)
    changes = payload.model_dump(exclude_unset=True)
    if "color" in changes and changes["color"] is None:
        changes.pop("color")
    target.update(changes)
    board_repo.save(scope, board)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "board.status_updated", "targetType": "board", "targetId": key,
         "agencyId": scope, "metadata": {"changes": {k: str(v) for k, v in changes.items()}}},
    )
    return _board_out(board)


@router.delete(
    "/board/statuses/{key}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def delete_status(
    key: str,
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_UPDATE)),
    board_repo: BoardRepository = Depends(get_board_repository),
    task_repo: TaskRepository = Depends(get_task_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    target = next((s for s in board.statuses if s["key"] == key), None)
    if target is None:
        raise AppError("UNKNOWN_STATUS", f"Unknown board status '{key}'.", 404)
    if target.get("system"):
        raise AppError("SYSTEM_STATUS", "Default board statuses cannot be deleted.", 409)
    # refuse to orphan tasks
    live = [t for t in task_repo.board(scope) if t.status_key == key]
    if live:
        raise AppError(
            "STATUS_NOT_EMPTY",
            f"{len(live)} task(s) still use this status — move them first.",
            409,
        )
    board.statuses = [s for s in board.statuses if s["key"] != key]
    board_repo.save(scope, board)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "board.status_deleted", "targetType": "board", "targetId": key,
         "agencyId": scope, "metadata": {}},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/board/statuses/reorder", dependencies=[Depends(rate_limit(WRITE_LIMIT))])
def reorder_statuses(
    payload: StatusReorder,
    ctx: RequestContext = Depends(require_permission(Permission.AGENCY_UPDATE)),
    board_repo: BoardRepository = Depends(get_board_repository),
) -> dict:
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    if set(payload.keys) != {s["key"] for s in board.statuses}:
        raise AppError(
            "REORDER_MISMATCH", "Reorder must include exactly the current status keys.", 422
        )
    for position, key in enumerate(payload.keys):
        for s in board.statuses:
            if s["key"] == key:
                s["position"] = position
    board_repo.save(scope, board)
    return _board_out(board)


# ----------------------------------------------------------------- tasks


@router.get("/tasks")
def list_tasks(
    response: Response,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    repo: TaskRepository = Depends(get_task_repository),
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    assignee: Annotated[str | None, Query(max_length=128)] = None,
    client_id: Annotated[str | None, Query(alias="clientId", max_length=128)] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    items, next_cursor = repo.list_tasks(
        agency_scope(ctx), status=status_filter, assignee=assignee,
        client_id=client_id, cursor=cursor, limit=limit,
    )
    if next_cursor:
        response.headers["X-Next-Cursor"] = next_cursor
    return {"items": [_task_out(t) for t in items], "nextCursor": next_cursor}


@router.get("/tasks/board")
def get_kanban(
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    repo: TaskRepository = Depends(get_task_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
) -> dict:
    """Everything the Kanban needs in one call: statuses + live tasks."""
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    tasks = repo.board(scope)
    columns: dict[str, list[dict[str, Any]]] = {
        s["key"]: [] for s in sorted(board.statuses, key=lambda x: x.get("position", 0))
    }
    for t in tasks:
        columns.setdefault(t.status_key, []).append(_task_out(t))
    return {"board": _board_out(board), "columns": columns, "total": len(tasks)}


@router.post(
    "/tasks",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_task(
    payload: TaskCreate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    board = board_repo.get(scope)
    status_key = payload.statusKey or "todo"
    _ensure_status(board, status_key)
    data = payload.model_dump()
    data.pop("statusKey", None)
    if data.get("recurrence") == "none":
        data["recurrence"] = None
    created = repo.create(
        scope, {**data, "statusKey": status_key, "createdBy": ctx.verified.uid}
    )
    stats_repo.apply_task_change(scope,
                                             before=None, after=created)
    _audit(audit, ctx, action="task.created", target_id=created.id,
           changes={"title": ("", created.title)})
    return _task_out(created)


@router.get("/tasks/{task_id}")
def get_task(
    task_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    repo: TaskRepository = Depends(get_task_repository),
) -> dict:
    return _task_out(repo.require(agency_scope(ctx), task_id))


@router.patch(
    "/tasks/{task_id}",
    dependencies=[
        Depends(require_permission(Permission.TASKS_WRITE)),
        Depends(rate_limit(WRITE_LIMIT)),
    ],
)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
    notifications=Depends(get_notification_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    changes = payload.model_dump(exclude_unset=True)
    expected = changes.pop("expectedVersion", None)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if "statusKey" in changes:
        _ensure_status(board_repo.get(scope), changes["statusKey"])
    if changes.get("recurrence") == "none":
        changes["recurrence"] = None
    extra: dict[str, Any] = {}
    before = repo.require(scope, task_id)
    if changes.get("statusKey") == "done":
        extra["completedAt"] = before.completed_at or server_now()
    elif "statusKey" in changes and changes["statusKey"] != "done":
        extra["completedAt"] = None
    updated = repo.update(
        scope, task_id, changes, actor_uid=ctx.verified.uid,
        expected_version=expected, extra_version_fields=extra,
    )
    stats_repo.apply_task_change(scope,
                                             before=before, after=updated)
    _audit(audit, ctx, action="task.updated", target_id=task_id,
           changes={k: ("-", str(v)) for k, v in changes.items()})
    # Assignee via PATCH must behave like POST /assign: notify the new owner
    # (e2e spec 07 — the task dialog assigns through PATCH).
    if "assigneeUid" in changes:
        target = changes["assigneeUid"]
        if target and target != before.assignee_uid and target != ctx.verified.uid:
            notifications.create(
                scope,
                recipient_id=target,
                type="task.assigned",
                title=f"{ctx.verified.email or 'Someone'} assigned you: {updated.title}",
                body=f"Priority {updated.priority} · due {updated.due_date or '—'}",
                link="/employee/tasks",
                actor_uid=ctx.verified.uid,
            )
    return _task_out(updated)


@router.post(
    "/tasks/{task_id}/move",
    dependencies=[
        Depends(require_permission(Permission.TASKS_WRITE)),
        Depends(rate_limit(WRITE_LIMIT)),
    ],
)
def move_task(
    task_id: str,
    payload: TaskMove,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    _ensure_status(board_repo.get(scope), payload.statusKey)
    before = repo.require(scope, task_id)
    moved = repo.move(
        scope, task_id, status_key=payload.statusKey, position=payload.position,
        actor_uid=ctx.verified.uid, expected_version=payload.expectedVersion,
    )
    stats_repo.apply_task_change(scope,
                                             before=before, after=moved)
    successor = None
    if moved.status_key == "done":
        successor = _spawn_recurring(repo, scope, moved, actor_uid=ctx.verified.uid)
        if successor is not None:
            stats_repo.apply_task_change(scope,
                                                     before=None, after=successor)
    _audit(audit, ctx, action="task.moved", target_id=task_id,
           changes={"statusKey": ("-", payload.statusKey),
                    "recurringSpawned": (False, successor is not None)})
    out = _task_out(moved)
    if successor is not None:
        out["recurringNextId"] = successor.id
    return out


@router.post("/tasks/{task_id}/assign")
def assign_task(
    task_id: str,
    payload: TaskAssign,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    notifications=Depends(get_notification_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    before = repo.require(scope, task_id)
    updated = repo.assign(scope, task_id, assignee_uid=payload.assigneeUid,
                          actor_uid=ctx.verified.uid)
    stats_repo.apply_task_change(scope,
                                             before=before, after=updated)
    _audit(audit, ctx, action="task.assigned", target_id=task_id,
           changes={"assigneeUid": ("-", str(payload.assigneeUid))})
    if payload.assigneeUid and payload.assigneeUid != ctx.verified.uid:
        notifications.create(
            scope,
            recipient_id=payload.assigneeUid,
            type="task.assigned",
            title=f"{ctx.verified.email or 'Someone'} assigned you: {updated.title}",
            body=f"Priority {updated.priority} · due {updated.due_date or '—'}",
            link="/employee/tasks",
            actor_uid=ctx.verified.uid,
        )
    return _task_out(updated)


@router.post("/tasks/bulk-assign")
def bulk_assign(
    payload: BulkAssign,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    notifications=Depends(get_notification_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    before_map = {
        t.id: t for t in (repo.get(scope, tid) for tid in payload.taskIds) if t
    }
    updated = repo.bulk_assign(
        scope, payload.taskIds, assignee_uid=payload.assigneeUid,
        actor_uid=ctx.verified.uid,
    )
    for tid in updated:
        after = repo.get(scope, tid)
        stats_repo.apply_task_change(scope,
                                     before=before_map.get(tid),
                                     after=after)
        if (
            payload.assigneeUid
            and payload.assigneeUid != ctx.verified.uid
            and (before_map.get(tid) is None or before_map[tid].assignee_uid != payload.assigneeUid)
            and after is not None
        ):
            notifications.create(
                scope,
                recipient_id=payload.assigneeUid,
                type="task.assigned",
                title=f"{ctx.verified.email or 'Someone'} assigned you: {after.title}",
                body=f"Priority {after.priority} · due {after.due_date or '—'}",
                link="/employee/tasks",
                actor_uid=ctx.verified.uid,
            )
    _audit(audit, ctx, action="task.bulk_assigned", target_id="batch",
           changes={"count": (0, len(updated)), "assigneeUid": ("-", str(payload.assigneeUid))})
    return {"updated": updated, "count": len(updated)}


@router.delete(
    "/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[
        Depends(require_permission(Permission.TASKS_WRITE)),
        Depends(rate_limit(WRITE_LIMIT)),
    ],
)
def delete_task(
    task_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> Response:
    scope = agency_scope(ctx)
    snapshot = repo.require(scope, task_id)
    repo.soft_delete(scope, task_id)
    stats_repo.apply_task_change(scope,
                                             before=snapshot, after=None)
    _audit(audit, ctx, action="task.deleted", target_id=task_id,
           changes={"isDeleted": (False, True)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# -------------------------------------------------------------- comments


@router.get("/tasks/{task_id}/comments")
def list_comments(
    task_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    repo: TaskRepository = Depends(get_task_repository),
) -> dict:
    comments = repo.list_comments(agency_scope(ctx), task_id)
    return {
        "items": [
            {
                "id": c.id,
                "authorUid": c.author_uid,
                "authorName": c.author_name,
                "body": c.body,
                "createdAt": c.created_at,
                "editedAt": c.edited_at,
            }
            for c in comments
        ]
    }


@router.post(
    "/tasks/{task_id}/comments",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def add_comment(
    task_id: str,
    payload: CommentCreate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    notifications=Depends(get_notification_repository),
) -> dict:
    scope = agency_scope(ctx)
    name = ((ctx.user or {}).get("displayName") or ctx.verified.email or "Team member")
    comment = repo.add_comment(
        scope, task_id, author_uid=ctx.verified.uid,
        author_name=name, body=payload.body.strip(),
    )
    task = repo.require(scope, task_id)
    if task.assignee_uid and task.assignee_uid != ctx.verified.uid:
        notifications.create(
            scope,
            recipient_id=task.assignee_uid,
            type="task.commented",
            title=f"{name} commented on: {task.title}",
            body=payload.body.strip()[:120],
            link="/employee/tasks",
            actor_uid=ctx.verified.uid,
        )
    return {"id": comment.id, "authorUid": comment.author_uid,
            "authorName": comment.author_name, "body": comment.body,
            "createdAt": comment.created_at}


@router.delete(
    "/tasks/{task_id}/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_comment(
    task_id: str,
    comment_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    # authorize first: authors may delete their own; admins may delete any
    existing = next(
        (c for c in repo.list_comments(scope, task_id) if c.id == comment_id), None
    )
    if existing is None:
        raise AppError("COMMENT_NOT_FOUND", "Comment not found.", 404)
    if existing.author_uid != ctx.verified.uid and ctx.verified.role != "agencyAdmin":
        raise AppError("FORBIDDEN", "You can only delete your own comments.", 403)
    repo.delete_comment(scope, task_id, comment_id)
    _audit(audit, ctx, action="task.comment_deleted", target_id=task_id,
           changes={"commentId": (comment_id, "")})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------- checklist


@router.put("/tasks/{task_id}/checklist")
def replace_checklist(
    task_id: str,
    payload: ChecklistReplace,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
) -> dict:
    updated = repo.set_checklist(
        agency_scope(ctx), task_id, payload.items, actor_uid=ctx.verified.uid
    )
    return _task_out(updated)


# ----------------------------------------------------------- templates


def _template_out(t) -> dict[str, Any]:
    return {
        "id": t.id,
        "name": t.name,
        "title": t.title,
        "description": t.description,
        "priority": t.priority,
        "statusKey": t.status_key,
        "labels": t.labels,
        "checklist": t.checklist,
        "serviceId": t.service_id,
        "createdBy": t.created_by,
        "createdAt": t.created_at,
        "updatedAt": t.updated_at,
    }


@router.get("/task-templates")
def list_templates(
    response: Response,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_READ)),
    repo: TaskTemplateRepository = Depends(get_template_repository),
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    items, next_cursor = repo.list(agency_scope(ctx), cursor=cursor, limit=limit)
    if next_cursor:
        response.headers["X-Next-Cursor"] = next_cursor
    return {"items": [_template_out(t) for t in items], "nextCursor": next_cursor}


@router.post(
    "/task-templates",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_template(
    payload: TemplateCreate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskTemplateRepository = Depends(get_template_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    template_id = new_doc_id()
    data = payload.model_dump()
    data["createdBy"] = ctx.verified.uid
    created = repo.create(scope, data, template_id=template_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "task_template.created", "targetType": "taskTemplate",
         "targetId": template_id, "agencyId": scope, "metadata": {"name": created.name}},
    )
    return _template_out(created)


@router.patch("/task-templates/{template_id}")
def update_template(
    template_id: str,
    payload: TemplateUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskTemplateRepository = Depends(get_template_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    repo.require(scope, template_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if "checklist" in changes and changes["checklist"] is not None:
        changes["checklist"] = [
            {"text": str(it.get("text", "")).strip()[:500], "done": False}
            for it in changes["checklist"]
            if str(it.get("text", "")).strip()
        ][:200]
    updated = repo.update(scope, template_id, changes)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "task_template.updated", "targetType": "taskTemplate",
         "targetId": template_id, "agencyId": scope,
         "metadata": {"changes": {k: str(v) for k, v in changes.items()}}},
    )
    return _template_out(updated)


@router.delete(
    "/task-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def delete_template(
    template_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskTemplateRepository = Depends(get_template_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    repo.require(scope, template_id)
    repo.delete(scope, template_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "task_template.deleted", "targetType": "taskTemplate",
         "targetId": template_id, "agencyId": scope, "metadata": {}},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/tasks/from-template",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_task_from_template(
    payload: TaskFromTemplate,
    ctx: RequestContext = Depends(require_permission(Permission.TASKS_WRITE)),
    repo: TaskRepository = Depends(get_task_repository),
    template_repo: TaskTemplateRepository = Depends(get_template_repository),
    board_repo: BoardRepository = Depends(get_board_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    template = template_repo.require(scope, payload.templateId)
    _ensure_status(board_repo.get(scope), template.status_key)
    created = repo.create(
        scope,
        {
            "title": payload.titleOverride or template.title,
            "description": template.description,
            "statusKey": template.status_key,
            "priority": template.priority,
            "dueDate": None,
            "labels": list(template.labels),
            "clientId": None,
            "serviceId": template.service_id,
            "assigneeUid": None,
            "createdBy": ctx.verified.uid,
            "recurrence": None,
            "checklist": [
                {"id": new_doc_id(), "text": str(it.get("text", ""))[:500], "done": False}
                for it in template.checklist
                if str(it.get("text", "")).strip()
            ],
        },
    )
    audit.append_activity(
        scope,
        {"actorUid": ctx.verified.uid, "actorRole": ctx.verified.role,
         "action": "task.created_from_template", "targetType": "task",
         "targetId": created.id, "agencyId": scope,
         "metadata": {"templateId": template.id}},
    )
    return _task_out(created)


__all__ = ["router"]

"""Daily reports + time entries API (brief §17.4).

Employees create/edit ONLY their own rows; owners review reports with a
comment and can read the whole team's time. Every author check re-derives the
actor from the verified token — never from the payload.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.api.v1.routers.notifications import get_notification_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_stats_repository,
    require_permission,
    require_role,
)
from app.core.errors import AppError
from app.core.ids import new_doc_id, validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.models.reporting import (
    MAX_NOTE_CHARS,
    MAX_REPORT_CHARS,
    validate_date,
    validate_hours,
)
from app.repositories.reporting import DailyReportRepository, TimeEntryRepository

router = APIRouter(tags=["reports"])
WRITE_LIMIT = "30/minute"


def get_daily_report_repository() -> DailyReportRepository:
    return DailyReportRepository()


def get_time_entry_repository() -> TimeEntryRepository:
    return TimeEntryRepository()


def _report_out(r) -> dict:
    return {
        "id": r.id,
        "authorUid": r.author_uid,
        "date": r.date,
        "content": r.content,
        "clientId": r.client_id,
        "reviewComment": r.review_comment,
        "reviewedBy": r.reviewed_by,
        "reviewedAt": r.reviewed_at,
        "status": r.status,
        "createdAt": r.created_at,
        "updatedAt": r.updated_at,
    }


def _entry_out(e) -> dict:
    return {
        "id": e.id,
        "uid": e.uid,
        "date": e.date,
        "hours": e.hours,
        "note": e.note,
        "clientId": e.client_id,
        "taskId": e.task_id,
        "createdAt": e.created_at,
        "updatedAt": e.updated_at,
    }


def _is_admin(ctx: RequestContext) -> bool:
    return ctx.role == "agencyAdmin"


# Editing window for employees' own entries (brief §17.2): corrections are
# allowed for 24h after creation; after that the row is frozen (owners can
# still fix anything). Empty createdAt (legacy rows) stays editable.
OWN_ENTRY_EDIT_WINDOW = timedelta(hours=24)


def _within_edit_window(created_at: str) -> bool:
    if not created_at:
        return True
    try:
        created = datetime.fromisoformat(created_at)
    except ValueError:
        return True
    if created.tzinfo is None:
        created = created.replace(tzinfo=UTC)
    return datetime.now(UTC) - created <= OWN_ENTRY_EDIT_WINDOW


def _assert_edit_window(ctx: RequestContext, created_at: str) -> None:
    if _is_admin(ctx):
        return
    if not _within_edit_window(created_at):
        raise AppError(
            "EDIT_WINDOW_CLOSED",
            "Employees can edit their own entries for 24 hours after creation. "
            "Ask your owner to make corrections after that.",
            409,
        )


# ------------------------------------------------------------- daily reports


class DailyReportCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    content: str = Field(min_length=1, max_length=MAX_REPORT_CHARS)
    clientId: str | None = None

    @field_validator("date")
    @classmethod
    def _d(cls, v: str) -> str:
        return validate_date(v)


class DailyReportUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str | None = None
    content: str | None = Field(default=None, min_length=1, max_length=MAX_REPORT_CHARS)
    clientId: str | None = None

    @field_validator("date")
    @classmethod
    def _d(cls, v: str | None) -> str | None:
        return validate_date(v) if v is not None else None


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str = Field(min_length=1, max_length=2000)


@router.post(
    "/daily-reports",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_daily_report(
    payload: DailyReportCreate,
    ctx: RequestContext = Depends(require_permission(Permission.DAILY_REPORTS_WRITE)),
    repo: DailyReportRepository = Depends(get_daily_report_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    if payload.clientId:
        validate_doc_id(payload.clientId, field="clientId")
    # one report per author per day — same-day edits go through PATCH
    existing, _ = repo.list_reports(
        scope, author_uid=ctx.uid, date=payload.date, limit=2
    )
    if existing:
        raise AppError(
            "REPORT_EXISTS",
            "You already have a report for that date — edit it instead.",
            409,
        )
    created = repo.create(
        scope,
        author_uid=ctx.uid,
        date=payload.date,
        content=payload.content,
        client_id=payload.clientId,
        report_id=new_doc_id(),
    )
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "report.created", "targetType": "dailyReport",
         "targetId": created.id, "agencyId": scope,
         "metadata": {"date": payload.date}},
    )
    return _report_out(created)


@router.get("/daily-reports")
def list_daily_reports(
    author_uid: Annotated[str | None, Query(alias="authorUid")] = None,
    date: Annotated[str | None, Query()] = None,
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    ctx: RequestContext = Depends(require_permission(Permission.DAILY_REPORTS_READ)),
    repo: DailyReportRepository = Depends(get_daily_report_repository),
) -> dict:
    scope = agency_scope(ctx)
    if not _is_admin(ctx):
        # employees always see ONLY their own reports, whatever was requested
        author_uid = ctx.uid
    items, next_cursor = repo.list_reports(
        scope, author_uid=author_uid, date=date, client_id=client_id,
        cursor=cursor, limit=limit,
    )
    return {"items": [_report_out(r) for r in items], "nextCursor": next_cursor}


@router.patch(
    "/daily-reports/{report_id}",
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def update_daily_report(
    report_id: str,
    payload: DailyReportUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.DAILY_REPORTS_WRITE)),
    repo: DailyReportRepository = Depends(get_daily_report_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    validate_doc_id(report_id, field="reportId")
    existing = repo.require(scope, report_id)
    if existing.author_uid != ctx.uid:
        # authors only — others get 404 so foreign reports don't leak
        raise AppError("REPORT_NOT_FOUND", "Daily report not found.", 404)
    _assert_edit_window(ctx, existing.created_at)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if "clientId" in changes and changes["clientId"]:
        validate_doc_id(changes["clientId"], field="clientId")
    if "date" in changes:
        # changing the date could collide with another of the author's reports
        clash, _ = repo.list_reports(
            scope, author_uid=existing.author_uid, date=changes["date"], limit=2
        )
        if any(r.id != report_id for r in clash):
            raise AppError(
                "REPORT_EXISTS", "You already have a report for that date.", 409
            )
    updated = repo.update(scope, report_id, changes)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "report.updated", "targetType": "dailyReport",
         "targetId": report_id, "agencyId": scope,
         "metadata": {"fields": sorted(changes)}},
    )
    return _report_out(updated)


@router.post(
    "/daily-reports/{report_id}/review",
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def review_daily_report(
    report_id: str,
    payload: ReviewIn,
    ctx: RequestContext = Depends(require_role("agencyAdmin")),
    repo: DailyReportRepository = Depends(get_daily_report_repository),
    notifications=Depends(get_notification_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    """Owner review: leave a comment on any report; the author is notified."""
    scope = agency_scope(ctx)
    validate_doc_id(report_id, field="reportId")
    existing = repo.require(scope, report_id)
    updated = repo.update(
        scope,
        report_id,
        {"reviewComment": payload.comment.strip(),
         "reviewedBy": ctx.uid,
         "reviewedAt": datetime.now(UTC).isoformat()},
    )
    if existing.author_uid != ctx.uid:
        notifications.create(
            scope,
            recipient_id=existing.author_uid,
            type="report.reviewed",
            title=f"Report reviewed: {existing.date}",
            body=payload.comment.strip()[:160],
            link="/employee",
            actor_uid=ctx.uid,
        )
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "report.reviewed", "targetType": "dailyReport",
         "targetId": report_id, "agencyId": scope, "metadata": {}},
    )
    return _report_out(updated)


# -------------------------------------------------------------- time entries


class TimeEntryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    hours: float
    note: str = Field(default="", max_length=MAX_NOTE_CHARS)
    clientId: str | None = None
    taskId: str | None = None

    @field_validator("date")
    @classmethod
    def _d(cls, v: str) -> str:
        return validate_date(v)

    @field_validator("hours")
    @classmethod
    def _h(cls, v: float) -> float:
        return validate_hours(v)


class TimeEntryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str | None = None
    hours: float | None = None
    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARS)
    clientId: str | None = None
    taskId: str | None = None

    @field_validator("date")
    @classmethod
    def _d(cls, v: str | None) -> str | None:
        return validate_date(v) if v is not None else None

    @field_validator("hours")
    @classmethod
    def _h(cls, v: float | None) -> float | None:
        return validate_hours(v) if v is not None else None


@router.post(
    "/time-entries",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("60/minute"))],
)
def create_time_entry(
    payload: TimeEntryCreate,
    ctx: RequestContext = Depends(require_permission(Permission.TIME_ENTRIES_WRITE)),
    repo: TimeEntryRepository = Depends(get_time_entry_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    if payload.clientId:
        validate_doc_id(payload.clientId, field="clientId")
    created = repo.create(
        scope,
        uid=ctx.uid,  # always the caller's own uid — never from the payload
        date=payload.date,
        hours=payload.hours,
        note=payload.note,
        client_id=payload.clientId,
        task_id=payload.taskId,
        entry_id=new_doc_id(),
    )
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "time.logged", "targetType": "timeEntry",
         "targetId": created.id, "agencyId": scope,
         "metadata": {"date": payload.date, "hours": payload.hours}},
    )
    stats_repo.apply_time_change(scope,
                                             before=None, after=created)
    return _entry_out(created)


@router.get("/time-entries")
def list_time_entries(
    uid: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query(alias="from")] = None,
    date_to: Annotated[str | None, Query(alias="to")] = None,
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ctx: RequestContext = Depends(require_permission(Permission.TIME_ENTRIES_WRITE)),
    repo: TimeEntryRepository = Depends(get_time_entry_repository),
) -> dict:
    scope = agency_scope(ctx)
    if not _is_admin(ctx):
        if uid and uid != ctx.uid:
            raise AppError("FORBIDDEN", "You can only view your own time entries.", 403)
        uid = ctx.uid  # employees are always scoped to themselves
    items, next_cursor = repo.list_entries(
        scope, uid=uid, date_from=date_from, date_to=date_to,
        client_id=client_id, cursor=cursor, limit=limit,
    )
    return {"items": [_entry_out(e) for e in items], "nextCursor": next_cursor}


@router.get("/time-entries/summary")
def time_entries_summary(
    uid: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query(alias="from")] = None,
    date_to: Annotated[str | None, Query(alias="to")] = None,
    ctx: RequestContext = Depends(require_permission(Permission.TIME_ENTRIES_WRITE)),
    repo: TimeEntryRepository = Depends(get_time_entry_repository),
) -> dict:
    scope = agency_scope(ctx)
    if not _is_admin(ctx):
        uid = ctx.uid
    total = repo.total_hours(scope, uid=uid, date_from=date_from, date_to=date_to)
    return {"totalHours": total, "scopedTo": uid or "all"}


@router.patch(
    "/time-entries/{entry_id}",
    dependencies=[Depends(rate_limit("60/minute"))],
)
def update_time_entry(
    entry_id: str,
    payload: TimeEntryUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.TIME_ENTRIES_WRITE)),
    repo: TimeEntryRepository = Depends(get_time_entry_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    validate_doc_id(entry_id, field="entryId")
    existing = repo.require(scope, entry_id)
    if existing.uid != ctx.uid and not _is_admin(ctx):
        raise AppError("TIME_ENTRY_NOT_FOUND", "Time entry not found.", 404)
    if existing.uid == ctx.uid:
        _assert_edit_window(ctx, existing.created_at)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if changes.get("clientId"):
        validate_doc_id(changes["clientId"], field="clientId")
    updated = repo.update(scope, entry_id, changes)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "time.updated", "targetType": "timeEntry",
         "targetId": entry_id, "agencyId": scope,
         "metadata": {"fields": sorted(changes)}},
    )
    stats_repo.apply_time_change(scope,
                                             before=existing, after=updated)
    return _entry_out(updated)


@router.delete(
    "/time-entries/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("60/minute"))],
)
def delete_time_entry(
    entry_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.TIME_ENTRIES_WRITE)),
    repo: TimeEntryRepository = Depends(get_time_entry_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> Response:
    scope = agency_scope(ctx)
    validate_doc_id(entry_id, field="entryId")
    existing = repo.require(scope, entry_id)
    if existing.uid != ctx.uid and not _is_admin(ctx):
        raise AppError("TIME_ENTRY_NOT_FOUND", "Time entry not found.", 404)
    if existing.uid == ctx.uid:
        _assert_edit_window(ctx, existing.created_at)
    repo.delete(scope, entry_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "time.deleted", "targetType": "timeEntry",
         "targetId": entry_id, "agencyId": scope, "metadata": {}},
    )
    stats_repo.apply_time_change(scope,
                                             before=existing, after=None)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router"]

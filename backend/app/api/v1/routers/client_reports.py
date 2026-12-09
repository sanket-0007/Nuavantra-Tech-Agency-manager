"""Client reports — auto monthly report + weekly team summary (§17.6).

GET   /reports/monthly       — assembled live: metric sections (ad/web/seo/
                               social), completed deliverables, plan text.
PATCH /reports/monthly/plan  — save the next-month plan (clients:write).
GET   /reports/weekly        — who did what / in progress / pending / next.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.v1.routers.clients import get_client_repository
from app.api.v1.routers.metrics import get_metric_repository
from app.api.v1.routers.reporting import get_time_entry_repository
from app.api.v1.routers.tasks import get_task_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_user_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.ids import validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.models.metric import METRIC_COUNTERS
from app.repositories.clients import ClientRepository
from app.repositories.metrics import MetricRepository
from app.repositories.monthly_reports import MAX_PLAN_CHARS, MonthlyReportRepository
from app.repositories.reporting import TimeEntryRepository
from app.repositories.tasks import TaskRepository

router = APIRouter(tags=["reports"])


def get_monthly_report_repository() -> MonthlyReportRepository:
    return MonthlyReportRepository()


class PlanIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clientId: str = Field(min_length=1, max_length=128)
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    plan: str = Field(max_length=MAX_PLAN_CHARS)


def _month_bounds(month: str) -> tuple[str, str]:
    try:
        parsed = datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise AppError("INVALID_MONTH", "month must be YYYY-MM.", 422) from exc
    start = parsed.replace(day=1)
    end = (
        start.replace(month=start.month + 1)
        if start.month < 12
        else start.replace(year=start.year + 1, month=1)
    )
    last_day = (end - timedelta(days=1)).day
    return start.strftime("%Y-%m-%d"), start.strftime(f"%Y-%m-{last_day:02d}")


def _totals(agg: dict[str, Any]) -> dict[str, float]:
    """Sum counter columns from an aggregate response (ignore derived ratios)."""
    out = {key: 0.0 for key in METRIC_COUNTERS}
    for row in agg.get("trend", []):
        for key in METRIC_COUNTERS:
            out[key] += float(row.get(key) or 0)
    return {k: round(v, 2) for k, v in out.items()}


def _iso_day(value: Any) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    return str(value or "")[:10]


def _task_brief(t) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "clientId": t.client_id,
        "statusKey": t.status_key,
        "priority": t.priority,
        "dueDate": t.due_date,
        "assigneeUid": t.assignee_uid,
    }


# ------------------------------------------------------------------ monthly


@router.get("/reports/monthly")
def monthly_report(
    client_id: Annotated[str, Query(alias="clientId")],
    month: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
    ctx: RequestContext = Depends(require_permission(Permission.REPORTS_READ)),
    clients: ClientRepository = Depends(get_client_repository),
    metrics: MetricRepository = Depends(get_metric_repository),
    tasks: TaskRepository = Depends(get_task_repository),
    plans: MonthlyReportRepository = Depends(get_monthly_report_repository),
) -> dict[str, Any]:
    scope = agency_scope(ctx)
    validate_doc_id(client_id, field="clientId")
    client = clients.require(scope, client_id)  # 404 unless same agency
    month = month or datetime.now(UTC).strftime("%Y-%m")
    date_from, date_to = _month_bounds(month)

    sections: dict[str, Any] = {}
    for key, category in (
        ("ads", "ad"),
        ("website", "web"),
        ("seo", "seo"),
        ("social", "social"),
    ):
        agg = metrics.aggregate(
            scope,
            client_id=client_id,
            category=category,
            date_from=date_from,
            date_to=date_to,
            group_by="day",
        )
        sections[key] = _totals(agg)

    # completed deliverables this month (client-scoped query; completedAt is
    # filtered in Python because Firestore allows one range field per query)
    visible, _ = tasks.list_tasks(scope, client_id=client_id, limit=500)
    deliverables = [
        {
            "id": t.id,
            "title": t.title,
            "completedAt": _iso_day(t.completed_at),
            "assigneeUid": t.assignee_uid,
        }
        for t in visible
        if t.status_key == "done"
        and t.completed_at
        and date_from <= _iso_day(t.completed_at) <= date_to
    ]
    deliverables.sort(key=lambda d: str(d["completedAt"] or ""))

    return {
        "clientId": client_id,
        "clientName": client.name,
        "month": month,
        "dateFrom": date_from,
        "dateTo": date_to,
        "sections": sections,
        "deliverables": deliverables,
        "plan": plans.get_plan(scope, client_id, month),
        "generatedAt": datetime.now(UTC).isoformat(),
    }


@router.patch(
    "/reports/monthly/plan",
    dependencies=[Depends(rate_limit("30/minute"))],
)
def save_plan(
    payload: PlanIn,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    clients: ClientRepository = Depends(get_client_repository),
    plans: MonthlyReportRepository = Depends(get_monthly_report_repository),
    audit=Depends(get_audit_repository),
) -> dict[str, Any]:
    scope = agency_scope(ctx)
    clients.require(scope, payload.clientId)  # 404 unless same agency
    record = plans.save_plan(scope, payload.clientId, payload.month, payload.plan)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "report.plan_saved", "targetType": "client",
         "targetId": payload.clientId, "agencyId": scope,
         "metadata": {"month": payload.month, "chars": len(payload.plan)}},
    )
    return {"ok": True, "clientId": payload.clientId, "month": payload.month,
            "plan": record["plan"], "updatedAt": record["updatedAt"]}


# ------------------------------------------------------------------- weekly


@router.get("/reports/weekly")
def weekly_summary(
    ctx: RequestContext = Depends(require_permission(Permission.REPORTS_READ)),
    tasks: TaskRepository = Depends(get_task_repository),
    time_entries: TimeEntryRepository = Depends(get_time_entry_repository),
    users=Depends(get_user_repository),
) -> dict[str, Any]:
    """Who did what / in progress / pending / next — real task + time data."""
    scope = agency_scope(ctx)
    now = datetime.now(UTC)
    week_start = (now - timedelta(days=now.weekday())).date()
    week_end = week_start + timedelta(days=6)
    today = now.date()

    members, _ = users.list_by_agency(scope, limit=100)
    name_of = {
        str(m.get("uid") or m.get("id") or ""): (
            m.get("displayName") or m.get("email") or ""
        )
        for m in members
        if str(m.get("role") or "") != "superAdmin"
    }

    visible, _ = tasks.list_tasks(scope, limit=500)
    week_start_iso, week_end_iso = week_start.isoformat(), week_end.isoformat()

    completed = [
        t for t in visible
        if t.status_key == "done"
        and t.completed_at
        and week_start_iso <= _iso_day(t.completed_at) <= week_end_iso
    ]
    in_progress = [t for t in visible if t.status_key == "in_progress"]
    pending = [
        t for t in visible
        if t.status_key not in ("done", "in_progress")
        and (t.due_date is None or t.due_date <= today.isoformat())
    ]
    overdue = [t for t in visible if t.status_key != "done" and t.due_date and t.due_date < today.isoformat()]

    priority_rank = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
    next_up = sorted(
        [t for t in visible if t.status_key != "done"],
        key=lambda t: (priority_rank.get(t.priority, 9), t.due_date or "9999-99-99"),
    )[:10]

    entries, _ = time_entries.list_entries(
        scope, date_from=week_start_iso, date_to=week_end_iso, limit=500
    )
    hours_by_uid: dict[str, float] = {}
    for e in entries:
        hours_by_uid[e.uid] = round(hours_by_uid.get(e.uid, 0) + e.hours, 2)

    def by_assignee(rows) -> list[dict[str, Any]]:
        grouped: dict[str, list[dict[str, Any]]] = {}
        for t in rows:
            grouped.setdefault(t.assignee_uid or "unassigned", []).append(_task_brief(t))
        return [
            {
                "uid": uid,
                "name": name_of.get(uid, uid if uid != "unassigned" else "Unassigned"),
                "tasks": grouped[uid],
            }
            for uid in sorted(grouped)
        ]

    return {
        "weekOf": week_start_iso,
        "weekEnd": week_end_iso,
        "generatedAt": now.isoformat(),
        "did": by_assignee(completed),
        "inProgress": by_assignee(in_progress),
        "pending": by_assignee(pending),
        "overdue": [_task_brief(t) for t in overdue],
        "next": [_task_brief(t) for t in next_up],
        "timeLogged": [
            {"uid": uid, "name": name_of.get(uid, uid), "hours": hours}
            for uid, hours in sorted(hours_by_uid.items(), key=lambda kv: -kv[1])
        ],
    }


__all__ = ["router", "get_monthly_report_repository"]

"""Owner overview dashboard API — real aggregates only (brief §17.4-1).

GET  /stats/overview — cards + chart series + alerts from `stats/current`
     (one pre-aggregated doc, transparently rebuilt on absence/rollover) plus
     a handful of small list queries for the alert feeds.
POST /stats/rebuild  — repair command: recompute from source collections.
Both are owner-only (agencyAdmin).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.routers.approvals import get_approval_repository
from app.api.v1.routers.clients import get_client_repository
from app.api.v1.routers.metrics import get_metric_repository
from app.api.v1.routers.presence import get_presence_repository
from app.api.v1.routers.reporting import get_daily_report_repository
from app.api.v1.routers.tasks import get_board_repository, get_task_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_stats_repository,
    get_user_repository,
    require_role,
)
from app.repositories.presence import PresenceRepository
from app.repositories.reporting import DailyReportRepository
from app.repositories.stats import StatsRepository

router = APIRouter(tags=["stats"])

PRESENCE_STALE_SECONDS = 150  # matches the presence heartbeat window (Phase 2)


def _iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


def _task_brief(t) -> dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "clientId": t.client_id,
        "assigneeUid": t.assignee_uid,
        "statusKey": t.status_key,
        "dueDate": t.due_date,
        "priority": t.priority,
    }


@router.get("/stats/overview")
def overview(
    ctx: RequestContext = Depends(require_role("agencyAdmin")),
    stats_repo: StatsRepository = Depends(get_stats_repository),
    tasks=Depends(get_task_repository),
    board_repo=Depends(get_board_repository),
    clients=Depends(get_client_repository),
    approvals=Depends(get_approval_repository),
    presence: PresenceRepository = Depends(get_presence_repository),
    users=Depends(get_user_repository),
    metrics=Depends(get_metric_repository),
    reports: DailyReportRepository = Depends(get_daily_report_repository),
) -> dict[str, Any]:
    """Cards, chart series and alert feeds for the owner dashboard.

    Cards/charts come from the pre-aggregated `stats/current` doc (1 read);
    alerts are small bounded list queries whose results the UI links to.
    """
    scope = agency_scope(ctx)
    stats = stats_repo.get_or_rebuild(scope)
    now = datetime.now(UTC)
    today = now.date().isoformat()

    # --- names for joins (one bounded query) --------------------------------
    members, _ = users.list_by_agency(scope, limit=100)
    name_of = {
        str(m.get("uid") or m.get("id") or ""): (
            m.get("displayName") or m.get("email") or ""
        )
        for m in members
    }
    role_of = {
        str(m.get("uid") or m.get("id") or ""): str(m.get("role") or "")
        for m in members
    }
    client_items, _ = clients.list(scope, limit=100)
    client_name = {c.id: c.name for c in client_items}

    # --- alerts --------------------------------------------------------------
    overdue_tasks = tasks.overdue(scope, today=today, limit=20)
    overdue_tasks = [t for t in overdue_tasks if not t.is_deleted]

    pending_approvals, _ = approvals.list(scope, response="pending", limit=100)
    stale_approvals = [a for a in pending_approvals if a.days_waiting > 2]

    presence_rows = presence.list_agency(scope)
    cutoff = (now - timedelta(seconds=PRESENCE_STALE_SECONDS)).isoformat()
    working_now = [
        p for p in presence_rows
        if p.get("state") == "working" and str(p.get("updatedAt") or "") >= cutoff
    ]
    idle_employees = [
        p for p in presence_rows
        if p.get("state") in ("working", "paused")
        and str(p.get("updatedAt") or "") < cutoff
    ]

    # employees with no report for today
    today_reports, _ = reports.list_reports(scope, date=today, limit=100)
    reported = {r.author_uid for r in today_reports}
    missing_reports = [
        {"uid": uid, "name": name_of.get(uid) or uid}
        for uid, role in role_of.items()
        if role == "employee" and uid not in reported
    ]

    # clients with no tasks at all (never touched)
    inactive_clients = [
        {"clientId": cid, "name": client_name.get(cid, cid)}
        for cid, prog in stats.client_progress.items()
        if prog.get("total", 0) == 0 and cid in client_name
    ]

    # --- chart series --------------------------------------------------------
    board = board_repo.get(scope)
    status_labels = {s["key"]: s.get("label", s["key"]) for s in board.statuses}
    tasks_by_status = [
        {"key": key, "label": status_labels.get(key, key), "count": count}
        for key, count in sorted(stats.tasks_by_status.items())
    ]
    workload = [
        {"uid": uid, "name": name_of.get(uid, uid), "activeTasks": count}
        for uid, count in sorted(stats.workload.items(), key=lambda kv: -kv[1])
        if role_of.get(uid, "employee") != "superAdmin"
    ]
    client_progress = [
        {
            "clientId": cid,
            "name": client_name.get(cid, cid),
            "completed": prog.get("completed", 0),
            "total": prog.get("total", 0),
        }
        for cid, prog in stats.client_progress.items()
        if cid in client_name
    ]
    monthly = metrics.aggregate(
        scope,
        date_from=(now - timedelta(days=365)).date().isoformat(),
        date_to=today,
        group_by="month",
    )["trend"]
    approval_stats = approvals.stats(scope)

    # --- team board (live presence joined with tasks) ------------------------
    task_index = {}
    if working_now or presence_rows:
        visible, _ = tasks.list_tasks(scope, limit=50)
        task_index = {t.id: t for t in visible}
    team_board = []
    for row in presence_rows:
        if row.get("state") == "offline":
            continue
        task = task_index.get(str(row.get("taskId") or ""))
        team_board.append(
            {
                "uid": row.get("uid"),
                "name": name_of.get(str(row.get("uid")), str(row.get("uid"))),
                "state": row.get("state"),
                "taskId": row.get("taskId"),
                "taskTitle": task.title if task else None,
                "clientName": client_name.get(task.client_id) if task and task.client_id else None,
                "statusKey": task.status_key if task else None,
                "updatedAt": row.get("updatedAt"),
                "fresh": str(row.get("updatedAt") or "") >= cutoff,
            }
        )

    cards = stats.cards()
    cards.update(
        {
            "overdueTasks": len(overdue_tasks),
            "awaitingApproval": len(stale_approvals),
            "employeesWorkingNow": len(working_now),
        }
    )

    return {
        "cards": cards,
        "charts": {
            "tasksByStatus": tasks_by_status,
            "workload": workload,
            "clientProgress": client_progress,
            "monthly": [
                {
                    "month": m.get("period"),
                    "impressions": m.get("impressions", 0),
                    "clicks": m.get("clicks", 0),
                    "leads": m.get("leads", 0),
                    "spend": m.get("spend", 0),
                }
                for m in monthly
            ],
            "approvals": {
                "byResponse": approval_stats["byResponse"],
                "avgTurnaroundDays": approval_stats["avgTurnaroundDays"],
            },
        },
        "alerts": {
            "overdueTasks": [_task_brief(t) for t in overdue_tasks],
            "staleApprovals": [
                {
                    "id": a.id,
                    "title": a.title,
                    "clientId": a.client_id,
                    "daysWaiting": a.days_waiting,
                    "channel": a.channel,
                }
                for a in stale_approvals
            ],
            "idleEmployees": [
                {
                    "uid": p.get("uid"),
                    "name": name_of.get(str(p.get("uid")), str(p.get("uid"))),
                    "state": p.get("state"),
                    "updatedAt": p.get("updatedAt"),
                }
                for p in idle_employees
            ],
            "inactiveClients": inactive_clients,
            "missingReports": missing_reports,
        },
        "teamBoard": team_board,
        "generatedAt": now.isoformat(),
        "statsUpdatedAt": stats.updated_at,
    }


@router.post("/stats/rebuild")
def rebuild(
    ctx: RequestContext = Depends(require_role("agencyAdmin")),
    stats_repo: StatsRepository = Depends(get_stats_repository),
) -> dict[str, Any]:
    """Repair command: recompute `stats/current` from source collections."""
    scope = agency_scope(ctx)
    stats = stats_repo.rebuild(scope)
    return {"ok": True, "cards": stats.cards(), "updatedAt": stats.updated_at}


__all__ = ["router"]

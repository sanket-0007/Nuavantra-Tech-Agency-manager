"""API v1 router assembly."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1.routers import (
    activity_logs,
    agencies,
    announcements,
    approvals,
    auth,
    client_reports,
    clients,
    employees,
    export,
    finance,
    health,
    invites,
    metrics,
    notifications,
    platform,
    presence,
    reporting,
    stats,
    tasks,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(invites.router)
api_router.include_router(employees.router)
api_router.include_router(clients.router)
api_router.include_router(export.router)
api_router.include_router(finance.router)
api_router.include_router(client_reports.router)
api_router.include_router(tasks.router)
api_router.include_router(approvals.router)
api_router.include_router(metrics.router)
api_router.include_router(presence.router)
api_router.include_router(reporting.router)
api_router.include_router(stats.router)
api_router.include_router(notifications.router)
api_router.include_router(agencies.router)
api_router.include_router(activity_logs.router)
api_router.include_router(announcements.router)
api_router.include_router(platform.router)

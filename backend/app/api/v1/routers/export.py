"""Data export (§17.5): agency export (owner only) + personal privacy
export, both requiring recent re-authentication, rate limited, audited.

Re-auth = the Firebase ID token's `auth_time` claim must be within
REAUTH_WINDOW_MINUTES — clients reauthenticate with their password
(firebase `reauthenticateWithCredential`) and force-refresh the token
before calling these endpoints.
"""

from __future__ import annotations

import csv
import io
import json
import time
from dataclasses import asdict, is_dataclass
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends

from app.api.v1.routers.client_reports import get_monthly_report_repository
from app.api.v1.routers.clients import get_client_repository, get_service_repository
from app.api.v1.routers.finance import get_invoice_repository
from app.api.v1.routers.metrics import get_metric_repository
from app.api.v1.routers.reporting import (
    get_daily_report_repository,
    get_time_entry_repository,
)
from app.api.v1.routers.tasks import get_task_repository, get_template_repository
from app.core.deps import (
    RequestContext,
    agency_scope,
    get_agency_repository,
    get_audit_repository,
    get_request_context,
    get_user_repository,
    require_role,
)
from app.core.errors import AppError
from app.core.rate_limit import rate_limit

router = APIRouter(tags=["export"])

REAUTH_WINDOW_MINUTES = 15
EXPORT_RATE = "10/hour"
MAX_ROWS_PER_COLLECTION = 5000

_FORMULA_PREFIXES = ("=", "+", "-", "@")


def _require_reauth(ctx: RequestContext) -> None:
    """Fail closed unless the credential was presented recently (§17.5)."""
    at = ctx.verified.auth_time
    if at is None:
        raise AppError(
            "REAUTH_REQUIRED",
            "Confirm your password to export data, then try again.",
            401,
        )
    age = time.time() - float(at)
    if age > REAUTH_WINDOW_MINUTES * 60:
        raise AppError(
            "REAUTH_REQUIRED",
            "Confirm your password to export data, then try again.",
            401,
        )


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return _jsonable(asdict(value))
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple | set):
        return [_jsonable(v) for v in value]
    if isinstance(value, str | int | float | bool) or value is None:
        return value
    return str(value)


def _drain(fetch, *args: Any, **kwargs: Any) -> list[dict[str, Any]]:
    """Page through a (items, nextCursor) list API until exhausted."""
    out: list[dict[str, Any]] = []
    cursor: str | None = None
    while len(out) < MAX_ROWS_PER_COLLECTION:
        items, cursor = fetch(*args, cursor=cursor, limit=200, **kwargs)
        out.extend(items)
        if not cursor:
            break
    return out[:MAX_ROWS_PER_COLLECTION]


def _escape_cell(value: Any) -> str:
    """CSV cell with formula-injection protection (§17.6)."""
    if value is None:
        return ""
    if isinstance(value, dict | list):
        text = json.dumps(value, ensure_ascii=False)
    elif isinstance(value, bool):
        text = "true" if value else "false"
    else:
        text = str(value)
    if text[:1] in _FORMULA_PREFIXES or text[:1] in ("\t", "\r"):
        text = "'" + text
    if any(c in text for c in (',', '"', "\n", "\r")):
        return '"' + text.replace('"', '""') + '"'
    return text


def _rows_to_csv(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return ""
    # stable union of keys across rows, original order first-seen
    keys: list[str] = []
    for row in rows:
        for k in row:
            if k not in keys:
                keys.append(k)
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(keys)
    for row in rows:
        writer.writerow([_escape_cell(row.get(k)) for k in keys])
    return buf.getvalue()


def _collect_agency(
    agency_id: str,
    *,
    agencies,
    users,
    clients,
    services,
    tasks,
    templates,
    metrics,
    daily_reports,
    time_entries,
    invoices,
    monthly_reports,
) -> dict[str, Any]:
    agency = agencies.get_by_id(agency_id)
    if agency is None:
        raise AppError("NOT_FOUND", "Agency not found.", 404)
    agency = {"id": agency_id, **agency}
    return {
        "agency": _jsonable(agency),
        "employees": _jsonable(_drain(users.list_by_agency, agency_id)),
        "clients": _jsonable(_drain(clients.list, agency_id)),
        "services": _jsonable(_drain(services.list, agency_id)),
        "tasks": _jsonable(_drain(tasks.list_tasks, agency_id)),
        "taskTemplates": _jsonable(_drain(templates.list, agency_id)),
        "metrics": _jsonable(_drain(metrics.list_metrics, agency_id)),
        "dailyReports": _jsonable(_drain(daily_reports.list_reports, agency_id)),
        "timeEntries": _jsonable(_drain(time_entries.list_entries, agency_id)),
        "invoices": _jsonable(_drain(invoices.list_invoices, agency_id)),
        "monthlyReportPlans": _jsonable(monthly_reports.list_plans(agency_id)),
    }


@router.post("/export/agency")
def export_agency(
    payload: dict[str, Any],
    ctx: RequestContext = Depends(require_role("agencyAdmin")),
    audit=Depends(get_audit_repository),
    agencies=Depends(get_agency_repository),
    users=Depends(get_user_repository),
    clients=Depends(get_client_repository),
    services=Depends(get_service_repository),
    tasks=Depends(get_task_repository),
    templates=Depends(get_template_repository),
    metrics=Depends(get_metric_repository),
    daily_reports=Depends(get_daily_report_repository),
    time_entries=Depends(get_time_entry_repository),
    invoices=Depends(get_invoice_repository),
    monthly_reports=Depends(get_monthly_report_repository),
    _rl: None = Depends(rate_limit(EXPORT_RATE)),
) -> dict[str, Any]:
    """Owner-only full-agency export (JSON or CSV bundle), re-auth gated."""
    _require_reauth(ctx)
    fmt = str(payload.get("format", "json")).lower()
    if fmt not in ("json", "csv"):
        raise AppError("VALIDATION", "format must be json or csv", 422)

    agency_id = agency_scope(ctx)
    data = _collect_agency(
        agency_id,
        agencies=agencies,
        users=users,
        clients=clients,
        services=services,
        tasks=tasks,
        templates=templates,
        metrics=metrics,
        daily_reports=daily_reports,
        time_entries=time_entries,
        invoices=invoices,
        monthly_reports=monthly_reports,
    )
    generated_at = datetime.now(UTC).isoformat()
    audit.append_activity(
        agency_id,
        {
            "actorUid": ctx.uid,
            "actorRole": ctx.role,
            "action": "agency.exported",
            "targetType": "agency",
            "targetId": agency_id,
            "metadata": {"format": fmt, "collections": sorted(data.keys())},
        },
    )
    if fmt == "json":
        return {
            "format": "json",
            "generatedAt": generated_at,
            "filename": f"nuavantra-export-{agency_id}.json",
            "data": data,
        }
    files = [
        {"name": f"{name}.csv", "content": _rows_to_csv(rows)}
        for name, rows in data.items()
        if name != "agency"
    ]
    files.insert(0, {"name": "agency.csv", "content": _rows_to_csv([data["agency"]])})
    return {
        "format": "csv",
        "generatedAt": generated_at,
        "filename": f"nuavantra-export-{agency_id}.zip.manifest.json",
        "files": files,
    }


@router.post("/export/self")
def export_self(
    ctx: RequestContext = Depends(get_request_context),
    audit=Depends(get_audit_repository),
    tasks=Depends(get_task_repository),
    daily_reports=Depends(get_daily_report_repository),
    time_entries=Depends(get_time_entry_repository),
    _rl: None = Depends(rate_limit(EXPORT_RATE)),
) -> dict[str, Any]:
    """Personal privacy export: everything this user produced (§17.5)."""
    _require_reauth(ctx)
    payload: dict[str, Any] = {
        "profile": _jsonable(ctx.user or {"uid": ctx.uid}),
        "dailyReports": _jsonable(_drain(daily_reports.list_reports, ctx.agency_id or "", author_uid=ctx.uid))
        if ctx.agency_id
        else [],
        "timeEntries": _jsonable(_drain(time_entries.list_entries, ctx.agency_id or "", uid=ctx.uid))
        if ctx.agency_id
        else [],
        "assignedTasks": _jsonable(_drain(tasks.list_tasks, ctx.agency_id or "", assignee=ctx.uid))
        if ctx.agency_id
        else [],
    }
    if ctx.agency_id:
        payload["activity"] = _jsonable(
            _drain(audit.list_activity, ctx.agency_id, actor_uid=ctx.uid)
        )
    if ctx.user:
        payload["profile"] = _jsonable(ctx.user)
    audit_id = None
    if ctx.agency_id:
        audit_id = audit.append_activity(
            ctx.agency_id,
            {
                "actorUid": ctx.uid,
                "actorRole": ctx.role,
                "action": "privacy.exported",
                "targetType": "user",
                "targetId": ctx.uid,
                "metadata": {"scope": "self"},
            },
        )
    return {
        "format": "json",
        "generatedAt": datetime.now(UTC).isoformat(),
        "filename": f"nuavantra-my-data-{ctx.uid}.json",
        "data": payload,
        "auditId": audit_id,
    }


__all__ = ["router"]

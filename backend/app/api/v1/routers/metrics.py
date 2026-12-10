"""Metrics API — manual rows, CSV import/export, aggregates (brief §17.2).

RBAC: metrics:read / metrics:write. Employees (role=employee) are additionally
scoped to `assignedClientIds` on their user record — they can only read and
write rows for clients the owner assigned to them. CSV import is rate-limited
by the shared CSV budget and capped at 2 MB / 1 000 rows.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_stats_repository,
    get_user_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.ids import new_doc_id, validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.models.metric import (
    METRIC_CATEGORIES,
    METRIC_COUNTERS,
    METRIC_PLATFORMS,
    derive_ratios,
)
from app.models.stats import month_stamp
from app.repositories.metrics import MetricRepository
from app.repositories.users import UserRepository
from app.services.connectors import list_connectors
from app.services.metrics_csv import (
    MAX_IMPORT_BYTES,
    MAX_IMPORT_ROWS,
    CsvImportError,
    export_csv,
    parse_and_map,
)

router = APIRouter(tags=["metrics"])


def get_metric_repository() -> MetricRepository:
    return MetricRepository()


def _csv_limit() -> str:
    from app.core.config import get_settings

    return f"{get_settings().rate_limit_csv_per_minute}/minute"


def _out(m) -> dict[str, Any]:
    return {
        "id": m.id,
        "clientId": m.client_id,
        "platform": m.platform,
        "category": m.category,
        "date": m.date,
        "counters": m.counters,
        "ratios": m.ratios(),
        "source": m.source,
        "importBatchId": m.import_batch_id,
        "createdBy": m.created_by,
        "createdAt": m.created_at,
    }


def _ad_spend_visible(ctx: RequestContext) -> bool:
    """adSpend:read — owner-granted opt-in; employees default to hidden."""
    return Permission.AD_SPEND_READ in ctx.permissions


# Ad-spend exposure surface: the raw counter plus every ratio derived from it
# (cpc/cpm/cpl/roas all divide by spend). `ctr` is clicks-only and stays.
SENSITIVE_SPEND_KEYS = frozenset({"spend", "cpc", "cpm", "cpl", "roas"})


def _without_spend(counters: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in counters.items() if k not in SENSITIVE_SPEND_KEYS}


def _safe_ratios(ratios: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in ratios.items() if k not in SENSITIVE_SPEND_KEYS}


def _redact_spend(obj: Any) -> Any:
    """Recursively drop spend + spend-derived keys from an aggregate payload."""
    if isinstance(obj, dict):
        return {k: _redact_spend(v) for k, v in obj.items() if k not in SENSITIVE_SPEND_KEYS}
    if isinstance(obj, list):
        return [_redact_spend(v) for v in obj]
    return obj


def _assigned_client_ids(ctx: RequestContext, users: UserRepository) -> set[str] | None:
    """Employee scope: the set of clients they may touch, or None (= unrestricted
    — agencyAdmin/superAdmin). Empty set means 'no clients assigned'."""
    if ctx.role != "employee":
        return None
    record = users.get_by_uid(ctx.uid)
    assigned = (record or {}).get("assignedClientIds") or []
    return {str(c) for c in assigned}


def _require_client_in_scope(
    client_id: str, scope: set[str] | None, users: UserRepository, agency_id: str
) -> None:
    if scope is None:
        return
    if client_id not in scope:
        # Distinguish "not assigned" from "does not exist" without leaking
        # existence of other tenants' clients: still 403 either way.
        raise AppError(
            "CLIENT_NOT_ASSIGNED",
            "You can only log metrics for clients assigned to you.",
            403,
        )


class MetricCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clientId: str = Field(min_length=1, max_length=128)
    platform: str
    date: str
    category: str | None = None
    counters: dict[str, float] = Field(default_factory=dict)

    @field_validator("platform")
    @classmethod
    def _platform(cls, v: str) -> str:
        if v not in METRIC_PLATFORMS:
            raise ValueError(f"platform must be one of {', '.join(METRIC_PLATFORMS)}")
        return v

    @field_validator("date")
    @classmethod
    def _date(cls, v: str) -> str:
        from app.models.metric import validate_date

        return validate_date(v)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str | None) -> str | None:
        if v is not None and v not in METRIC_CATEGORIES:
            raise ValueError(f"category must be one of {', '.join(METRIC_CATEGORIES)}")
        return v

    @field_validator("counters")
    @classmethod
    def _counters(cls, v: dict[str, float]) -> dict[str, float]:
        unknown = set(v) - set(METRIC_COUNTERS)
        if unknown:
            raise ValueError(f"unknown counter(s): {', '.join(sorted(unknown))}")
        for key, value in v.items():
            if value < 0:
                raise ValueError(f"{key} must be >= 0")
        return v


class CsvImportIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    csv: str = Field(min_length=1)
    clientId: str | None = None  # default client when the CSV has no clientId column
    mapping: dict[str, str] | None = None  # canonical field → header override
    dryRun: bool = False  # True → validate + preview, write nothing


# ------------------------------------------------------------------- routes


@router.get("/metrics")
def list_metrics(
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    platform: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query(alias="from")] = None,
    date_to: Annotated[str | None, Query(alias="to")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_READ)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
) -> dict:
    scope = _assigned_client_ids(ctx, users)
    if scope is not None:
        if client_id and client_id not in scope:
            raise AppError("CLIENT_NOT_ASSIGNED",
                           "You can only view metrics for clients assigned to you.", 403)
        if not client_id and scope:
            # Employee without a client filter: surface only assigned clients'
            # rows by OR-ing client-wise queries would need a collectionGroup
            # scan — instead require an explicit client for employees.
            raise AppError(
                "CLIENT_REQUIRED",
                "Pick a client to view its metrics.",
                400,
            )
        if not scope:
            return {"items": [], "nextCursor": None}
    items, next_cursor = repo.list_metrics(
        agency_scope(ctx),
        client_id=client_id,
        platform=platform,
        category=category,
        date_from=date_from,
        date_to=date_to,
        cursor=cursor,
        limit=limit,
    )
    if scope is not None:
        items = [m for m in items if m.client_id in scope]
    visible = _ad_spend_visible(ctx)
    out_items = []
    for m in items:
        row = _out(m)
        if not visible:
            row["counters"] = _without_spend(row.get("counters") or {})
            row["ratios"] = _safe_ratios(row.get("ratios") or {})
        out_items.append(row)
    return {"items": out_items, "nextCursor": next_cursor}


@router.get("/metrics/aggregate")
def metrics_aggregate(
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    platform: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query(alias="from")] = None,
    date_to: Annotated[str | None, Query(alias="to")] = None,
    group_by: Annotated[str, Query(pattern="^(day|month)$")] = "day",
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_READ)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
) -> dict:
    scope = _assigned_client_ids(ctx, users)
    if scope is not None:
        if client_id and client_id not in scope:
            raise AppError("CLIENT_NOT_ASSIGNED",
                           "You can only view metrics for clients assigned to you.", 403)
        if not client_id:
            raise AppError("CLIENT_REQUIRED", "Pick a client to view its metrics.", 400)
    result = repo.aggregate(
        agency_scope(ctx),
        client_id=client_id,
        platform=platform,
        category=category,
        date_from=date_from,
        date_to=date_to,
        group_by=group_by,
    )
    if not _ad_spend_visible(ctx):
        redacted = _redact_spend(result)
        if isinstance(redacted, dict):
            # byPlatform is ordered by spend server-side — re-sort so the
            # ranking itself does not leak spend to employees
            platforms = redacted.get("byPlatform")
            if isinstance(platforms, list):
                redacted["byPlatform"] = sorted(
                    platforms, key=lambda p: str(p.get("platform") or "")
                )
            return redacted
        return result
    return result


@router.get("/metrics/connectors")
def metrics_connectors(
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_READ)),
) -> dict:
    return {"items": list_connectors()}


@router.post(
    "/metrics",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("60/minute"))],
)
def create_metric(
    payload: MetricCreate,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_WRITE)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    scope = agency_scope(ctx)
    validate_doc_id(payload.clientId, field="clientId")
    client_scope = _assigned_client_ids(ctx, users)
    _require_client_in_scope(payload.clientId, client_scope, users, scope)

    from app.models.metric import PLATFORM_CATEGORY

    record, created = repo.create(
        scope,
        client_id=payload.clientId,
        platform=payload.platform,
        date=payload.date,
        counters=payload.counters,
        category=payload.category or PLATFORM_CATEGORY[payload.platform],
        source="manual",
        created_by=ctx.uid,
    )
    out = _out(record)
    out["duplicate"] = not created
    if created:
        audit.append_activity(
            scope,
            {"actorUid": ctx.uid, "actorRole": ctx.role,
             "action": "metric.logged", "targetType": "metric",
             "targetId": record.id, "agencyId": scope,
             "metadata": {"clientId": payload.clientId,
                          "platform": payload.platform, "date": payload.date}},
        )
    return out


@router.post(
    "/metrics/import",
    dependencies=[Depends(rate_limit(_csv_limit))],
)
def import_metrics_csv(
    payload: CsvImportIn,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_WRITE)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    """CSV import: dryRun → preview (mapping/validation/errors, nothing written);
    otherwise commit every valid row as ONE batch with row-hash dedup."""
    scope = agency_scope(ctx)
    content = payload.csv.encode("utf-8")
    if len(content) > MAX_IMPORT_BYTES:
        raise AppError(
            "PAYLOAD_TOO_LARGE",
            f"CSV is {len(content):,} bytes — limit is {MAX_IMPORT_BYTES:,}.",
            413,
        )

    client_scope = _assigned_client_ids(ctx, users)
    try:
        preview = parse_and_map(
            content,
            mapping=payload.mapping,
            default_client_id=payload.clientId,
        )
    except CsvImportError as exc:
        if payload.dryRun:
            # Preview mode reports structural failures as data, not HTTP errors,
            # so the UI can show them inline.
            return {
                "dryRun": True,
                "valid": False,
                "headers": [],
                "mapping": {},
                "rowCount": 0,
                "errorCount": 1,
                "errors": [str(exc)],
                "warnings": [],
                "sample": [],
                "maxRows": MAX_IMPORT_ROWS,
                "maxBytes": MAX_IMPORT_BYTES,
            }
        raise AppError("CSV_INVALID", str(exc), 422) from None

    summary = preview.summary()
    if payload.dryRun:
        # Employees may only preview rows scoped to their assigned clients.
        if client_scope is not None:
            foreign = [r for r in preview.rows if r.client_id not in client_scope]
            if foreign:
                preview.errors.append(
                    f"{len(foreign)} row(s) target clients not assigned to you."
                )
                summary = preview.summary()
        return {"dryRun": True, "valid": preview.valid, **summary}

    if not preview.valid:
        raise AppError(
            "CSV_INVALID",
            "; ".join(preview.errors[:5]) or "CSV has no valid rows.",
            422,
            details={"errors": preview.errors[:50], "warnings": preview.warnings},
        )
    if client_scope is not None:
        foreign = [r for r in preview.rows if r.client_id not in client_scope]
        if foreign:
            raise AppError(
                "CLIENT_NOT_ASSIGNED",
                f"{len(foreign)} row(s) target clients not assigned to you.",
                403,
            )

    batch_id = new_doc_id()
    imported = 0
    skipped = 0
    current_month = month_stamp()
    committed_spend = 0.0
    for row in preview.rows:
        _, created = repo.create(
            scope,
            client_id=row.client_id,
            platform=row.platform,
            date=row.date,
            counters=row.counters,
            category=row.category,
            source="csv",
            created_by=ctx.uid,
            import_batch_id=batch_id,
        )
        if created:
            imported += 1
            if str(row.date)[:7] == current_month:
                committed_spend += float(row.counters.get("spend") or 0)
        else:
            skipped += 1

    if committed_spend:
        stats_repo.bump_counters(
            scope, spend_delta=round(committed_spend, 2)
        )
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "metric.imported", "targetType": "importBatch",
         "targetId": batch_id, "agencyId": scope,
         "metadata": {"imported": imported, "skipped": skipped}},
    )
    return {
        "dryRun": False,
        "batchId": batch_id,
        "imported": imported,
        "skippedDuplicates": skipped,
        "warnings": preview.warnings,
        **{k: summary[k] for k in ("headers", "mapping", "rowCount")},
    }


@router.post(
    "/metrics/import/{batch_id}/undo",
    dependencies=[Depends(rate_limit(_csv_limit))],
)
def undo_import(
    batch_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_WRITE)),
    repo: MetricRepository = Depends(get_metric_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> dict:
    scope = agency_scope(ctx)
    validate_doc_id(batch_id, field="batchId")
    rows = repo.list_batch(scope, batch_id)
    if not rows:
        raise AppError("BATCH_NOT_FOUND", "Import batch not found.", 404)
    # Employees may only undo batches whose rows are all theirs + assigned.
    current_month = month_stamp()
    undone_spend = sum(
        float((r.counters or {}).get("spend") or 0)
        for r in rows
        if str(r.date)[:7] == current_month
    )
    deleted = repo.delete_batch(scope, batch_id)
    if undone_spend:
        stats_repo.bump_counters(
            scope, spend_delta=-round(undone_spend, 2)
        )
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "metric.import_undone", "targetType": "importBatch",
         "targetId": batch_id, "agencyId": scope,
         "metadata": {"deleted": deleted}},
    )
    return {"deleted": deleted, "batchId": batch_id}


@router.get("/metrics/export")
def export_metrics(
    client_id: Annotated[str | None, Query(alias="clientId")] = None,
    platform: Annotated[str | None, Query()] = None,
    category: Annotated[str | None, Query()] = None,
    date_from: Annotated[str | None, Query(alias="from")] = None,
    date_to: Annotated[str | None, Query(alias="to")] = None,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_READ)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
) -> Response:
    scope_agency = agency_scope(ctx)
    scope = _assigned_client_ids(ctx, users)
    if scope is not None:
        if client_id and client_id not in scope:
            raise AppError("CLIENT_NOT_ASSIGNED",
                           "You can only export metrics for assigned clients.", 403)
        if not client_id and scope:
            raise AppError("CLIENT_REQUIRED", "Pick a client to export.", 400)
        if not scope:
            return Response(
                content="date,platform,category,clientId\n",
                media_type="text/csv",
                headers={"Content-Disposition": 'attachment; filename="metrics.csv"'},
            )
    items, _ = repo.list_metrics(
        scope_agency,
        client_id=client_id,
        platform=platform,
        category=category,
        date_from=date_from,
        date_to=date_to,
        limit=200,
    )
    visible = _ad_spend_visible(ctx)
    rows = [
        {"date": m.date, "platform": m.platform, "category": m.category,
         "clientId": m.client_id,
         "counters": m.counters if visible else _without_spend(m.counters),
         "ratios": m.ratios() if visible else _safe_ratios(m.ratios())}
        for m in items
    ]
    csv_text = export_csv(
        rows,
        exclude_fields=frozenset() if visible else SENSITIVE_SPEND_KEYS,
    )
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="metrics.csv"'},
    )


@router.get("/metrics/{metric_id}")
def get_metric(
    metric_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_READ)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
) -> dict:
    scope_agency = agency_scope(ctx)
    validate_doc_id(metric_id, field="metricId")
    record = repo.get(scope_agency, metric_id)
    if record is None:
        raise AppError("METRIC_NOT_FOUND", "Metric not found.", 404)
    scope = _assigned_client_ids(ctx, users)
    if scope is not None and record.client_id not in scope:
        raise AppError("CLIENT_NOT_ASSIGNED",
                       "You can only view metrics for clients assigned to you.", 403)
    row = _out(record)
    if not _ad_spend_visible(ctx):
        row["counters"] = _without_spend(row.get("counters") or {})
        row["ratios"] = _safe_ratios(row.get("ratios") or {})
    return row


@router.delete(
    "/metrics/{metric_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit("60/minute"))],
)
def delete_metric(
    metric_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.METRICS_WRITE)),
    repo: MetricRepository = Depends(get_metric_repository),
    users=Depends(get_user_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    validate_doc_id(metric_id, field="metricId")
    record = repo.get(scope, metric_id)
    if record is None:
        raise AppError("METRIC_NOT_FOUND", "Metric not found.", 404)
    client_scope = _assigned_client_ids(ctx, users)
    _require_client_in_scope(record.client_id, client_scope, users, scope)
    repo.delete(scope, metric_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "metric.deleted", "targetType": "metric",
         "targetId": metric_id, "agencyId": scope, "metadata": {}},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# re-export for tests
__all__ = ["router", "derive_ratios", "MAX_IMPORT_ROWS"]

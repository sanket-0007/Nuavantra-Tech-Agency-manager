"""Finance tracker — invoices, reminders, retainers, profitability (§17.5).

Every route is gated by finance:read / finance:write (defined in the central
matrix; agencyAdmin holds both by default, employees do NOT unless the owner
toggles them on). Retainer edits go through /finance so the financial field
is never writable via the clients surface.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status

from app.api.v1.routers.clients import get_client_repository
from app.api.v1.routers.reporting import get_time_entry_repository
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
from app.models.finance import Invoice
from app.repositories.clients import ClientRepository
from app.repositories.finance import InvoiceRepository
from app.repositories.reporting import TimeEntryRepository
from app.schemas.finance import InvoiceCreate, InvoiceUpdate, RetainerIn

router = APIRouter(tags=["finance"])

WRITE_LIMIT = "30/minute"


def get_invoice_repository() -> InvoiceRepository:
    return InvoiceRepository()


def _today() -> str:
    return datetime.now(UTC).date().isoformat()


def _invoice_out(inv: Invoice, *, today: str | None = None) -> dict[str, Any]:
    today = today or _today()
    return {
        "id": inv.id,
        "clientId": inv.client_id,
        "amount": inv.amount,
        "issueDate": inv.issue_date,
        "dueDate": inv.due_date,
        "status": inv.effective_status(today),  # may be derived "overdue"
        "storedStatus": inv.status,
        "notes": inv.notes,
        "paidAt": inv.paid_at or None,
        "createdAt": inv.created_at,
        "updatedAt": inv.updated_at,
    }


def _month_bounds(month: str | None) -> tuple[str, str]:
    if month:
        try:
            parsed = datetime.strptime(month, "%Y-%m")
        except ValueError as exc:
            raise AppError("INVALID_MONTH", "month must be YYYY-MM.", 422) from exc
        start = parsed.replace(day=1)
    else:
        now = datetime.now(UTC)
        start = now.replace(day=1)
    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)
    last_day = (end - timedelta(days=1)).day
    return start.strftime("%Y-%m-%d"), start.strftime(f"%Y-%m-{last_day:02d}")


# ------------------------------------------------------------------ invoices


@router.get("/finance/invoices")
def list_invoices(
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    client_id: Annotated[str | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_READ)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
) -> dict[str, Any]:
    if status_filter not in (None, "draft", "sent", "paid", "overdue"):
        raise AppError("INVALID_STATUS", "status must be draft/sent/paid/overdue.", 422)
    if client_id:
        validate_doc_id(client_id, field="clientId")
    scope = agency_scope(ctx)
    items, next_cursor = repo.list_invoices(
        scope, status=status_filter, client_id=client_id, cursor=cursor, limit=limit
    )
    today = _today()
    return {"items": [_invoice_out(i, today=today) for i in items], "nextCursor": next_cursor}


@router.post(
    "/finance/invoices",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_invoice(
    payload: InvoiceCreate,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_WRITE)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
    clients: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
) -> dict[str, Any]:
    scope = agency_scope(ctx)
    clients.require(scope, payload.clientId)  # 404 unless same agency
    created = repo.create(scope, payload.model_dump())
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "invoice.created", "targetType": "invoice",
         "targetId": created.id, "agencyId": scope,
         "metadata": {"amount": created.amount, "clientId": created.client_id}},
    )
    return _invoice_out(created)


@router.get("/finance/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_READ)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
) -> dict[str, Any]:
    validate_doc_id(invoice_id, field="invoiceId")
    return _invoice_out(repo.require(agency_scope(ctx), invoice_id))


@router.patch(
    "/finance/invoices/{invoice_id}",
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def update_invoice(
    invoice_id: str,
    payload: InvoiceUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_WRITE)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
    clients: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
) -> dict[str, Any]:
    validate_doc_id(invoice_id, field="invoiceId")
    scope = agency_scope(ctx)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if "clientId" in changes:
        clients.require(scope, changes["clientId"])
    updated = repo.update(scope, invoice_id, changes)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "invoice.updated", "targetType": "invoice",
         "targetId": invoice_id, "agencyId": scope,
         "metadata": {"fields": sorted(changes)}},
    )
    return _invoice_out(updated)


@router.delete(
    "/finance/invoices/{invoice_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def delete_invoice(
    invoice_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_WRITE)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    validate_doc_id(invoice_id, field="invoiceId")
    scope = agency_scope(ctx)
    repo.delete(scope, invoice_id)
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "invoice.deleted", "targetType": "invoice",
         "targetId": invoice_id, "agencyId": scope, "metadata": {}},
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ----------------------------------------------------------------- reminders


@router.get("/finance/reminders")
def payment_reminders(
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_READ)),
    repo: InvoiceRepository = Depends(get_invoice_repository),
    clients: ClientRepository = Depends(get_client_repository),
) -> dict[str, Any]:
    """Overdue first, then sent invoices due within 7 days — copy-ready text."""
    scope = agency_scope(ctx)
    today = _today()
    horizon = (datetime.now(UTC) + timedelta(days=7)).date().isoformat()
    all_invoices, _ = repo.list_invoices(scope, limit=100)
    client_items, _ = clients.list(scope, limit=100)
    names = {c.id: c.name for c in client_items}

    overdue = [i for i in all_invoices if i.effective_status(today) == "overdue"]
    upcoming = [
        i for i in all_invoices
        if i.status == "sent" and today <= i.due_date <= horizon
    ]
    overdue.sort(key=lambda i: i.due_date)
    upcoming.sort(key=lambda i: i.due_date)

    def message(inv: Invoice, client_name: str, *, is_late: bool) -> str:
        when = (
            f"was due on {inv.due_date}"
            if is_late
            else f"is due on {inv.due_date}"
        )
        return (
            f"Hi {client_name}, a quick reminder that invoice for "
            f"${inv.amount:,.2f} {when}. Please let us know the payment "
            f"status — happy to resend the details if needed. Thank you!"
        )

    items = []
    for inv in overdue + upcoming:
        name = names.get(inv.client_id, "there")
        is_late = inv.effective_status(today) == "overdue"
        items.append(
            {
                **_invoice_out(inv, today=today),
                "clientName": names.get(inv.client_id),
                "kind": "overdue" if is_late else "due_soon",
                "message": message(inv, name, is_late=is_late),
            }
        )
    return {"items": items}


# ----------------------------------------------------------------- retainers


@router.get("/finance/retainers")
def list_retainers(
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_READ)),
    clients: ClientRepository = Depends(get_client_repository),
) -> dict[str, Any]:
    scope = agency_scope(ctx)
    items, _ = clients.list(scope, limit=100)
    return {
        "items": [
            {
                "clientId": c.id,
                "name": c.name,
                "status": c.status,
                "retainerMonthly": c.retainer_monthly,
            }
            for c in items
        ]
    }


@router.patch(
    "/finance/clients/{client_id}/retainer",
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def set_retainer(
    client_id: str,
    payload: RetainerIn,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_WRITE)),
    clients: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
) -> dict[str, Any]:
    validate_doc_id(client_id, field="clientId")
    scope = agency_scope(ctx)
    existing = clients.require(scope, client_id)
    updated = clients.update(scope, client_id, {"retainerMonthly": payload.retainerMonthly})
    audit.append_activity(
        scope,
        {"actorUid": ctx.uid, "actorRole": ctx.role,
         "action": "retainer.changed", "targetType": "client",
         "targetId": client_id, "agencyId": scope,
         "metadata": {"from": existing.retainer_monthly,
                      "to": updated.retainer_monthly}},
    )
    return {
        "clientId": client_id,
        "name": updated.name,
        "retainerMonthly": updated.retainer_monthly,
    }


# -------------------------------------------------------------- profitability


@router.get("/finance/profitability")
def profitability(
    month: Annotated[str | None, Query(pattern=r"^\d{4}-\d{2}$")] = None,
    ctx: RequestContext = Depends(require_permission(Permission.FINANCE_READ)),
    clients: ClientRepository = Depends(get_client_repository),
    time_entries: TimeEntryRepository = Depends(get_time_entry_repository),
    users=Depends(get_user_repository),
) -> dict[str, Any]:
    """Retainer vs logged hours × employee cost rate (this month by default)."""
    scope = agency_scope(ctx)
    date_from, date_to = _month_bounds(month)

    client_items, _ = clients.list(scope, limit=100)
    entries, _ = time_entries.list_entries(
        scope, date_from=date_from, date_to=date_to, limit=500
    )
    members, _ = users.list_by_agency(scope, limit=100)
    rate_of = {
        str(m.get("uid") or m.get("id") or ""): float(m.get("costRateHourly") or 0)
        for m in members
    }

    hours_by_client: dict[str, float] = {}
    cost_by_client: dict[str, float] = {}
    for e in entries:
        if not e.client_id:
            continue
        hours_by_client[e.client_id] = round(
            hours_by_client.get(e.client_id, 0) + e.hours, 2
        )
        cost_by_client[e.client_id] = round(
            cost_by_client.get(e.client_id, 0) + e.hours * rate_of.get(e.uid, 0.0), 2
        )

    rows: list[dict[str, Any]] = []
    totals_retainer = totals_cost = 0.0
    for c in client_items:
        retainer = c.retainer_monthly
        hours = hours_by_client.get(c.id, 0.0)
        cost = cost_by_client.get(c.id, 0.0)
        profit = round(retainer - cost, 2)
        rows.append(
            {
                "clientId": c.id,
                "name": c.name,
                "status": c.status,
                "retainerMonthly": retainer,
                "hours": hours,
                "cost": cost,
                "profit": profit,
                "marginPct": round((profit / retainer * 100), 1) if retainer else None,
            }
        )
        totals_retainer += retainer
        totals_cost += cost
    rows.sort(key=lambda r: r["profit"])
    totals_profit = round(totals_retainer - totals_cost, 2)
    return {
        "month": (month or datetime.now(UTC).strftime("%Y-%m")),
        "dateFrom": date_from,
        "dateTo": date_to,
        "clients": rows,
        "totals": {
            "retainer": round(totals_retainer, 2),
            "cost": round(totals_cost, 2),
            "profit": totals_profit,
            "marginPct": round(totals_profit / totals_retainer * 100, 1)
            if totals_retainer
            else None,
        },
    }


__all__ = ["router", "get_invoice_repository"]

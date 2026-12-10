"""Invoice repository — subcollection `agencies/{aid}/invoices` (§17.5).

Queries stay composite-index-free on purpose: list either filters by an
equality field (clientId/status handled in Python) or orders by dueDate,
never both — the emulator validates indexes strictly.
"""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.models.finance import INVOICE_STATUSES, Invoice
from app.repositories.base import fetch_page, server_now


class InvoiceRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("invoices")
        )

    def create(self, agency_id: str, data: dict[str, Any], *, invoice_id: str | None = None) -> Invoice:
        invoice_id = invoice_id or new_doc_id()
        record = Invoice(
            id=invoice_id,
            agency_id=agency_id,
            client_id=str(data.get("clientId") or ""),
            amount=float(data.get("amount") or 0),
            issue_date=str(data.get("issueDate") or ""),
            due_date=str(data.get("dueDate") or ""),
            status=str(data.get("status") or "draft"),
            notes=str(data.get("notes") or ""),
        )
        if record.status not in INVOICE_STATUSES:
            raise AppError("INVALID_STATUS", "Unknown invoice status.", 422)
        record.created_at = server_now().isoformat()
        record.updated_at = record.created_at
        if record.status == "paid":
            record.paid_at = record.created_at
        self._col(agency_id).document(invoice_id).set(record.to_record())
        return record

    def get(self, agency_id: str, invoice_id: str) -> Invoice | None:
        snap = self._col(agency_id).document(invoice_id).get()
        if not snap.exists:
            return None
        return Invoice.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, invoice_id: str) -> Invoice:
        found = self.get(agency_id, invoice_id)
        if found is None:
            raise AppError("INVOICE_NOT_FOUND", "Invoice not found.", 404)
        return found

    def update(self, agency_id: str, invoice_id: str, changes: dict[str, Any]) -> Invoice:
        invoice = self.require(agency_id, invoice_id)
        payload: dict[str, Any] = {"updatedAt": server_now().isoformat()}
        if "status" in changes:
            status = str(changes["status"])
            if status not in INVOICE_STATUSES:
                raise AppError("INVALID_STATUS", "Unknown invoice status.", 422)
            payload["status"] = status
            if status == "paid" and not invoice.paid_at:
                payload["paidAt"] = server_now().isoformat()
            if status != "paid":
                payload["paidAt"] = None
        for key in ("amount", "issueDate", "dueDate", "notes", "clientId"):
            if key in changes:
                payload[key] = changes[key]
        self._col(agency_id).document(invoice_id).update(payload)
        return self.require(agency_id, invoice_id)

    def delete(self, agency_id: str, invoice_id: str) -> None:
        self.require(agency_id, invoice_id)
        self._col(agency_id).document(invoice_id).delete()

    def list_invoices(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        client_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[Invoice], str | None]:
        """List invoices; `status` may be draft/sent/paid/overdue (derived)."""
        col = self._col(agency_id)
        if client_id:
            # equality only — sort in Python (no composite index needed)
            docs = list(col.where(filter=FieldFilter("clientId", "==", client_id)).stream())
            invoices = [Invoice.from_record(d.id, d.to_dict() or {}) for d in docs]
            invoices.sort(key=lambda i: (i.due_date, i.id), reverse=True)
            if status:
                invoices = [i for i in invoices if _matches(invoice=i, status=status)]
            return invoices[:limit], None
        # default: dueDate DESC (fetch_page orders by order_field; single-field
        # orderBy needs no composite index)
        page, next_cursor = fetch_page(
            col,
            cursor=cursor,
            limit=limit,
            builder=lambda data, doc_id: Invoice.from_record(doc_id, data),
            order_field="dueDate",
        )
        invoices = list(page)
        if status:
            invoices = [i for i in invoices if _matches(invoice=i, status=status)]
        return invoices, next_cursor


def _matches(*, invoice: Invoice, status: str) -> bool:
    from datetime import UTC, datetime

    today = datetime.now(UTC).date().isoformat()
    return invoice.effective_status(today) == status

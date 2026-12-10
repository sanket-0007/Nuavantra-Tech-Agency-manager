"""Finance models — invoices (brief §17.5, lightweight tracker).

Status is stored as draft/sent/paid; "overdue" is DERIVED at read time
(sent && dueDate < today && not paid) so no cron job is ever needed.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.repositories.base import SCHEMA_VERSION, server_now

INVOICE_STATUSES = ("draft", "sent", "paid")


def _iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


@dataclass
class Invoice:
    id: str
    agency_id: str
    client_id: str
    amount: float
    issue_date: str  # YYYY-MM-DD
    due_date: str  # YYYY-MM-DD
    status: str = "draft"  # draft | sent | paid (overdue is derived)
    notes: str = ""
    paid_at: str = ""
    created_at: str = ""
    updated_at: str = ""
    schema_version: int = SCHEMA_VERSION

    def effective_status(self, today: str) -> str:
        """draft | sent | paid | overdue — overdue derived from dueDate."""
        if self.status == "paid":
            return "paid"
        if self.status == "sent" and self.due_date and self.due_date < today:
            return "overdue"
        return self.status

    def is_overdue(self, today: str) -> bool:
        return self.effective_status(today) == "overdue"

    @classmethod
    def from_record(cls, doc_id: str, data: dict[str, Any]) -> Invoice:
        try:
            amount = float(data.get("amount") or 0)
        except (TypeError, ValueError):
            amount = 0.0
        return cls(
            id=doc_id,
            agency_id=str(data.get("agencyId") or ""),
            client_id=str(data.get("clientId") or ""),
            amount=round(amount, 2),
            issue_date=str(data.get("issueDate") or ""),
            due_date=str(data.get("dueDate") or ""),
            status=str(data.get("status") or "draft"),
            notes=str(data.get("notes") or ""),
            paid_at=_iso(data.get("paidAt")),
            created_at=_iso(data.get("createdAt")),
            updated_at=_iso(data.get("updatedAt")),
            schema_version=int(data.get("schemaVersion") or SCHEMA_VERSION),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "clientId": self.client_id,
            "amount": self.amount,
            "issueDate": self.issue_date,
            "dueDate": self.due_date,
            "status": self.status,
            "notes": self.notes,
            "paidAt": self.paid_at or None,
            "createdAt": self.created_at or server_now().isoformat(),
            "updatedAt": self.updated_at or server_now().isoformat(),
            "schemaVersion": self.schema_version,
        }

"""ApprovalRepository — tenant-scoped client-approval log."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.approval import Approval
from app.repositories.base import fetch_page, server_now


class ApprovalRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("approvals")

    def create(self, agency_id: str, data: dict[str, Any], *, approval_id: str) -> Approval:
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "response": data.get("response", "pending"),
            "feedback": data.get("feedback", ""),
            "respondedAt": data.get("respondedAt"),
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": 1,
        }
        self._col(agency_id).document(approval_id).set(record)
        return Approval.from_record(approval_id, record)

    def get(self, agency_id: str, approval_id: str) -> Approval | None:
        snap = self._col(agency_id).document(approval_id).get()
        if not snap.exists:
            return None
        return Approval.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, approval_id: str) -> Approval:
        found = self.get(agency_id, approval_id)
        if found is None:
            raise AppError("APPROVAL_NOT_FOUND", "Approval not found.", 404)
        return found

    def update(self, agency_id: str, approval_id: str, changes: dict[str, Any]) -> Approval:
        self._col(agency_id).document(approval_id).update(
            {**changes, "updatedAt": server_now()}
        )
        return self.require(agency_id, approval_id)

    def delete(self, agency_id: str, approval_id: str) -> None:
        self._col(agency_id).document(approval_id).delete()

    def list(
        self,
        agency_id: str,
        *,
        response: str | None = None,
        client_id: str | None = None,
        cursor: str | None = None,
        limit: int = 25,
    ) -> tuple[list[Approval], str | None]:
        col = self._col(agency_id)
        query: Any = col.where(filter=FieldFilter("agencyId", "==", agency_id))
        if response:
            query = query.where(filter=FieldFilter("response", "==", response))
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        if response or client_id:
            # bounded agency-scale scan, ordered in memory
            docs = list(query.limit(500).stream())
            docs.sort(
                key=lambda d: str((d.to_dict() or {}).get("sentAt") or ""),
                reverse=True,
            )
            start = 0
            if cursor:
                import base64

                last_id = base64.urlsafe_b64decode(cursor.encode()).decode()
                for i, d in enumerate(docs):
                    if d.id == last_id:
                        start = i + 1
                        break
            page = docs[start : start + limit]
            items = [Approval.from_record(d.id, d.to_dict() or {}) for d in page]
            next_cursor = None
            if len(page) == limit and start + limit < len(docs):
                import base64

                next_cursor = base64.urlsafe_b64encode(page[-1].id.encode()).decode()
            return items, next_cursor
        return fetch_page(
            query, cursor=cursor, limit=limit, order_field="sentAt",
            builder=lambda data, id_: Approval.from_record(id_, data),
        )

    def stats(self, agency_id: str) -> dict[str, Any]:
        """Turnaround + pending aggregates over the agency's approvals."""
        from app.models.approval import RESPONDED

        docs = list(self._col(agency_id).limit(500).stream())
        items = [Approval.from_record(d.id, d.to_dict() or {}) for d in docs]
        by_response = {r: 0 for r in ("pending", "approved", "changes_requested", "no_response")}
        turnarounds: list[int] = []
        pending_waiting: list[int] = []
        for a in items:
            by_response[a.response] = by_response.get(a.response, 0) + 1
            if a.response in RESPONDED:
                ta = a.turnaround_days
                if ta is not None:
                    turnarounds.append(ta)
            elif a.response == "pending":
                pending_waiting.append(a.days_waiting)
        return {
            "total": len(items),
            "byResponse": by_response,
            "avgTurnaroundDays": round(sum(turnarounds) / len(turnarounds), 1)
            if turnarounds
            else None,
            "maxTurnaroundDays": max(turnarounds) if turnarounds else None,
            "pendingCount": by_response.get("pending", 0),
            "longestPendingDays": max(pending_waiting) if pending_waiting else 0,
            "pendingOver3Days": sum(1 for d in pending_waiting if d > 3),
        }

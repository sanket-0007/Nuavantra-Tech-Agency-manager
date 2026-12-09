"""Monthly client report plan storage — `agencies/{aid}/monthlyReports`.

The report SECTIONS (ads/web/seo/social/deliverables) are computed live from
metrics + tasks; only the authored "next month plan" text is persisted here,
keyed `{clientId}_{YYYY-MM}`.
"""

from __future__ import annotations

from typing import Any

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.repositories.base import SCHEMA_VERSION, server_now

MAX_PLAN_CHARS = 5000


class MonthlyReportRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _doc(self, agency_id: str, client_id: str, month: str):
        validate_doc_id(agency_id, field="agencyId")
        validate_doc_id(client_id, field="clientId")
        if len(month) != 7 or month[4] != "-":
            raise AppError("INVALID_MONTH", "month must be YYYY-MM.", 422)
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("monthlyReports")
            .document(f"{client_id}_{month}")
        )

    def list_plans(self, agency_id: str) -> list[dict[str, Any]]:
        """All stored plans for one agency (data export, §17.5)."""
        validate_doc_id(agency_id, field="agencyId")
        snap = (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("monthlyReports")
            .stream()
        )
        return [d.to_dict() for d in snap]

    def get_plan(self, agency_id: str, client_id: str, month: str) -> str:
        snap = self._doc(agency_id, client_id, month).get()
        if not snap.exists:
            return ""
        return str((snap.to_dict() or {}).get("plan") or "")

    def save_plan(self, agency_id: str, client_id: str, month: str, plan: str) -> dict[str, Any]:
        if len(plan) > MAX_PLAN_CHARS:
            raise AppError(
                "PLAN_TOO_LONG", f"Plan must be {MAX_PLAN_CHARS} characters or fewer.", 422
            )
        now = server_now().isoformat()
        record = {
            "agencyId": agency_id,
            "clientId": client_id,
            "month": month,
            "plan": plan,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
        }
        self._doc(agency_id, client_id, month).set(record)
        return record

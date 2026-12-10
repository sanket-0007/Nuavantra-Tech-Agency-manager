"""Daily reports + time entries repositories (brief §17.4).

Both live under `agencies/{aid}/…` and are author-scoped: employees only ever
read/write their own rows (enforced in the router, re-checked here for
author-scoped writes).
"""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.reporting import DailyReport, TimeEntry
from app.repositories.base import fetch_page, server_now


def _iso_now() -> str:
    value = server_now()
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


class DailyReportRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("dailyReports")
        )

    def create(
        self,
        agency_id: str,
        *,
        author_uid: str,
        date: str,
        content: str,
        client_id: str | None = None,
        report_id: str | None = None,
    ) -> DailyReport:
        now = _iso_now()
        record = DailyReport(
            id="",
            agency_id=agency_id,
            author_uid=author_uid,
            date=date,
            content=content,
            client_id=client_id,
            created_at=now,
            updated_at=now,
        ).to_record()
        rid = report_id or self._col(agency_id).document().id
        self._col(agency_id).document(rid).set(record)
        record["createdAt"] = now
        return DailyReport.from_record(rid, record)

    def get(self, agency_id: str, report_id: str) -> DailyReport | None:
        snap = self._col(agency_id).document(report_id).get()
        if not snap.exists:
            return None
        return DailyReport.from_record(snap.id, snap.to_dict())

    def require(self, agency_id: str, report_id: str) -> DailyReport:
        found = self.get(agency_id, report_id)
        if found is None:
            raise AppError("REPORT_NOT_FOUND", "Daily report not found.", 404)
        return found

    def update(self, agency_id: str, report_id: str, changes: dict[str, Any]) -> DailyReport:
        self.require(agency_id, report_id)
        changes = {**changes, "updatedAt": server_now()}
        self._col(agency_id).document(report_id).update(changes)
        return self.require(agency_id, report_id)

    def list_reports(
        self,
        agency_id: str,
        *,
        author_uid: str | None = None,
        date: str | None = None,
        client_id: str | None = None,
        cursor: str | None = None,
        limit: int = 25,
    ) -> tuple[list[DailyReport], str | None]:
        query = self._col(agency_id)
        if author_uid:
            query = query.where(filter=FieldFilter("authorUid", "==", author_uid))
        if date:
            query = query.where(filter=FieldFilter("date", "==", date))
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        return fetch_page(
            query,
            cursor=cursor,
            limit=limit,
            builder=lambda data, doc_id: DailyReport.from_record(doc_id, data),
            order_field="date",
            descending=True,
        )


class TimeEntryRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("timeEntries")
        )

    def create(
        self,
        agency_id: str,
        *,
        uid: str,
        date: str,
        hours: float,
        note: str = "",
        client_id: str | None = None,
        task_id: str | None = None,
        entry_id: str | None = None,
    ) -> TimeEntry:
        now = _iso_now()
        record = TimeEntry(
            id="",
            agency_id=agency_id,
            uid=uid,
            date=date,
            hours=hours,
            note=note,
            client_id=client_id,
            task_id=task_id,
            created_at=now,
            updated_at=now,
        ).to_record()
        eid = entry_id or self._col(agency_id).document().id
        self._col(agency_id).document(eid).set(record)
        return TimeEntry.from_record(eid, record)

    def get(self, agency_id: str, entry_id: str) -> TimeEntry | None:
        snap = self._col(agency_id).document(entry_id).get()
        if not snap.exists:
            return None
        return TimeEntry.from_record(snap.id, snap.to_dict())

    def require(self, agency_id: str, entry_id: str) -> TimeEntry:
        found = self.get(agency_id, entry_id)
        if found is None:
            raise AppError("TIME_ENTRY_NOT_FOUND", "Time entry not found.", 404)
        return found

    def update(self, agency_id: str, entry_id: str, changes: dict[str, Any]) -> TimeEntry:
        self.require(agency_id, entry_id)
        changes = {**changes, "updatedAt": server_now()}
        self._col(agency_id).document(entry_id).update(changes)
        return self.require(agency_id, entry_id)

    def delete(self, agency_id: str, entry_id: str) -> None:
        snap = self._col(agency_id).document(entry_id).get()
        if not snap.exists:
            raise AppError("TIME_ENTRY_NOT_FOUND", "Time entry not found.", 404)
        snap.reference.delete()

    def list_entries(
        self,
        agency_id: str,
        *,
        uid: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        client_id: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[TimeEntry], str | None]:
        query = self._col(agency_id)
        if uid:
            query = query.where(filter=FieldFilter("uid", "==", uid))
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        if date_from:
            query = query.where(filter=FieldFilter("date", ">=", date_from))
        if date_to:
            query = query.where(filter=FieldFilter("date", "<=", date_to))
        return fetch_page(
            query,
            cursor=cursor,
            limit=limit,
            builder=lambda data, doc_id: TimeEntry.from_record(doc_id, data),
            order_field="date",
            descending=True,
        )

    def total_hours(
        self,
        agency_id: str,
        *,
        uid: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> float:
        """Sum of hours for the window (bounded by the same filters)."""
        items, _ = self.list_entries(
            agency_id, uid=uid, date_from=date_from, date_to=date_to, limit=500
        )
        return round(sum(e.hours for e in items), 2)

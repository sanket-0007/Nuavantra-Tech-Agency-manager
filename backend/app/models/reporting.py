"""Daily reports + time entries (brief §17.4).

Daily report: an employee's own end-of-day write-up; the owner reviews it with
a comment. Time entry: hours an employee logs against a day (optionally a
client/task). Both are strictly per-author — employees touch only their own.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

MAX_REPORT_CHARS = 8_000
MAX_NOTE_CHARS = 500
MAX_HOURS_PER_DAY = 24.0


def _iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value or "")


@dataclass(slots=True)
class DailyReport:
    id: str
    agency_id: str
    author_uid: str
    date: str  # YYYY-MM-DD
    content: str
    client_id: str | None = None
    review_comment: str = ""
    reviewed_by: str | None = None
    reviewed_at: str | None = None
    created_at: str = ""
    updated_at: str = ""
    schema_version: int = 1

    @property
    def status(self) -> str:
        return "reviewed" if self.review_comment or self.reviewed_at else "awaiting_review"

    @classmethod
    def from_record(cls, doc_id: str, data: dict[str, Any]) -> DailyReport:
        return cls(
            id=doc_id,
            agency_id=str(data.get("agencyId") or ""),
            author_uid=str(data.get("authorUid") or ""),
            date=str(data.get("date") or ""),
            content=str(data.get("content") or ""),
            client_id=data.get("clientId"),
            review_comment=str(data.get("reviewComment") or ""),
            reviewed_by=data.get("reviewedBy"),
            reviewed_at=_iso(data.get("reviewedAt")) or None,
            created_at=_iso(data.get("createdAt")),
            updated_at=_iso(data.get("updatedAt")),
            schema_version=int(data.get("schemaVersion") or 1),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "authorUid": self.author_uid,
            "date": self.date,
            "content": self.content,
            "clientId": self.client_id,
            "reviewComment": self.review_comment,
            "reviewedBy": self.reviewed_by,
            "reviewedAt": self.reviewed_at,
            "createdAt": self.created_at or datetime.now(UTC).isoformat(),
            "updatedAt": self.updated_at or datetime.now(UTC).isoformat(),
            "schemaVersion": self.schema_version,
        }


@dataclass(slots=True)
class TimeEntry:
    id: str
    agency_id: str
    uid: str  # who logged the time
    date: str  # YYYY-MM-DD
    hours: float
    note: str = ""
    client_id: str | None = None
    task_id: str | None = None
    created_at: str = ""
    updated_at: str = ""
    schema_version: int = 1

    @classmethod
    def from_record(cls, doc_id: str, data: dict[str, Any]) -> TimeEntry:
        try:
            hours = float(data.get("hours") or 0)
        except (TypeError, ValueError):
            hours = 0.0
        return cls(
            id=doc_id,
            agency_id=str(data.get("agencyId") or ""),
            uid=str(data.get("uid") or ""),
            date=str(data.get("date") or ""),
            hours=hours,
            note=str(data.get("note") or ""),
            client_id=data.get("clientId"),
            task_id=data.get("taskId"),
            created_at=_iso(data.get("createdAt")),
            updated_at=_iso(data.get("updatedAt")),
            schema_version=int(data.get("schemaVersion") or 1),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "uid": self.uid,
            "date": self.date,
            "hours": self.hours,
            "note": self.note,
            "clientId": self.client_id,
            "taskId": self.task_id,
            "createdAt": self.created_at or datetime.now(UTC).isoformat(),
            "updatedAt": self.updated_at or datetime.now(UTC).isoformat(),
            "schemaVersion": self.schema_version,
        }


def validate_date(value: str) -> str:
    from datetime import datetime as _dt

    try:
        parsed = _dt.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid date {value!r} — expected YYYY-MM-DD") from exc
    if parsed.strftime("%Y-%m-%d") != value:
        raise ValueError(f"invalid date {value!r} — expected YYYY-MM-DD")
    return value


def validate_hours(value: float) -> float:
    if not 0 < value <= MAX_HOURS_PER_DAY:
        raise ValueError(f"hours must be > 0 and <= {MAX_HOURS_PER_DAY}")
    return round(value, 2)

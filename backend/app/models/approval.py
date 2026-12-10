"""Approval records — `agencies/{agencyId}/approvals/{approvalId}`.

Owner logs what was sent to a client (date + channel), then records the
response. On `approved` with a linked task, the task auto-moves to the
"Approved - Ready to Finalize" board status and the assignee is notified.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.repositories.base import SCHEMA_VERSION

APPROVAL_CHANNELS = ("email", "whatsapp", "slack", "call", "other")
APPROVAL_RESPONSES = ("pending", "approved", "changes_requested", "no_response")
RESPONDED = ("approved", "changes_requested")

# Board status (brief §17): where approved work lands automatically.
APPROVED_STATUS_KEY = "approved_ready"
APPROVED_STATUS_LABEL = "Approved - Ready to Finalize"


def days_between(start: Any, end: Any) -> int:
    """Whole days between two datetimes (ISO strings or datetime), min 0."""
    def _parse(v: Any) -> datetime:
        if isinstance(v, datetime):
            return v if v.tzinfo else v.replace(tzinfo=UTC)
        if isinstance(v, str) and v:
            try:
                parsed = datetime.fromisoformat(v.replace("Z", "+00:00"))
                return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
            except ValueError:
                pass
        return datetime.now(UTC)

    delta = _parse(end) - _parse(start)
    return max(0, delta.days)


@dataclass(slots=True)
class Approval:
    id: str
    agency_id: str
    task_id: str | None
    client_id: str
    title: str
    channel: str
    response: str
    feedback: str
    sent_at: Any
    responded_at: Any
    created_by: str
    created_at: Any
    updated_at: Any
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, id_: str, data: dict[str, Any]) -> Approval:
        return cls(
            id=id_,
            agency_id=data.get("agencyId", ""),
            task_id=data.get("taskId"),
            client_id=data.get("clientId", ""),
            title=data.get("title", ""),
            channel=data.get("channel", "email"),
            response=data.get("response", "pending"),
            feedback=data.get("feedback", ""),
            sent_at=data.get("sentAt"),
            responded_at=data.get("respondedAt"),
            created_by=data.get("createdBy", ""),
            created_at=data.get("createdAt"),
            updated_at=data.get("updatedAt"),
            schema_version=int(data.get("schemaVersion", SCHEMA_VERSION)),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "taskId": self.task_id,
            "clientId": self.client_id,
            "title": self.title,
            "channel": self.channel,
            "response": self.response,
            "feedback": self.feedback,
            "sentAt": self.sent_at,
            "respondedAt": self.responded_at,
            "createdBy": self.created_by,
            "createdAt": self.created_at,
            "updatedAt": self.updated_at,
            "schemaVersion": self.schema_version,
        }

    @property
    def days_waiting(self) -> int:
        """Days waiting so far: until the response, else until now."""
        return days_between(self.sent_at, self.responded_at or datetime.now(UTC))

    @property
    def turnaround_days(self) -> int | None:
        """Days from sent to response (only once responded)."""
        if self.response not in RESPONDED or not self.responded_at:
            return None
        return days_between(self.sent_at, self.responded_at)

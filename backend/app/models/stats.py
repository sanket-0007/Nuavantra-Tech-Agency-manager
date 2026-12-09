"""Pre-aggregated agency stats — `agencies/{agencyId}/stats/current` (brief §17.4-1).

One document the overview dashboard reads (single Firestore read) instead of
streaming every task/client/metric. Counters are maintained by transactional
`bump`s from the mutation routers; time-window fields carry period stamps and
force a rebuild on rollover; `rebuild()` is the repair path.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.repositories.base import SCHEMA_VERSION


def week_stamp(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    iso = now.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def month_stamp(now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    return now.strftime("%Y-%m")


@dataclass(slots=True)
class AgencyStats:
    total_clients: int = 0
    active_clients: int = 0
    total_tasks: int = 0
    tasks_by_status: dict[str, int] = field(default_factory=dict)
    workload: dict[str, int] = field(default_factory=dict)  # uid → active tasks
    client_progress: dict[str, dict[str, int]] = field(default_factory=dict)
    completed_this_week: int = 0
    week_stamp: str = field(default_factory=week_stamp)
    spend_this_month: float = 0.0
    hours_this_month: float = 0.0
    month_stamp: str = field(default_factory=month_stamp)
    updated_at: str = ""
    schema_version: int = SCHEMA_VERSION

    @classmethod
    def from_record(cls, data: dict[str, Any]) -> AgencyStats:
        return cls(
            total_clients=int(data.get("totalClients") or 0),
            active_clients=int(data.get("activeClients") or 0),
            total_tasks=int(data.get("totalTasks") or 0),
            tasks_by_status={str(k): int(v) for k, v in
                             (data.get("tasksByStatus") or {}).items()},
            workload={str(k): int(v) for k, v in (data.get("workload") or {}).items()},
            client_progress={
                str(k): {"completed": int(v.get("completed", 0)),
                         "total": int(v.get("total", 0))}
                for k, v in (data.get("clientProgress") or {}).items()
                if isinstance(v, dict)
            },
            completed_this_week=int(data.get("completedThisWeek") or 0),
            week_stamp=str(data.get("weekStamp") or week_stamp()),
            spend_this_month=float(data.get("spendThisMonth") or 0),
            hours_this_month=float(data.get("hoursThisMonth") or 0),
            month_stamp=str(data.get("monthStamp") or month_stamp()),
            updated_at=str(data.get("updatedAt") or ""),
            schema_version=int(data.get("schemaVersion") or SCHEMA_VERSION),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "totalClients": self.total_clients,
            "activeClients": self.active_clients,
            "totalTasks": self.total_tasks,
            "tasksByStatus": self.tasks_by_status,
            "workload": self.workload,
            "clientProgress": self.client_progress,
            "completedThisWeek": self.completed_this_week,
            "weekStamp": self.week_stamp,
            "spendThisMonth": round(self.spend_this_month, 2),
            "hoursThisMonth": round(self.hours_this_month, 2),
            "monthStamp": self.month_stamp,
            "updatedAt": self.updated_at or datetime.now(UTC).isoformat(),
            "schemaVersion": self.schema_version,
        }

    def cards(self) -> dict[str, Any]:
        return {
            "totalClients": self.total_clients,
            "activeClients": self.active_clients,
            "totalTasks": self.total_tasks,
            "tasksInProgress": self.tasks_by_status.get("in_progress", 0),
            "completedThisWeek": self.completed_this_week,
            "spendThisMonth": round(self.spend_this_month, 2),
            "hoursThisMonth": round(self.hours_this_month, 2),
        }

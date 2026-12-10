"""Stats repository — transactional bumps + full rebuild (brief §17.4-1).

`current` is a single document per agency. Mutations call the reconcile /
bump helpers immediately after their write (the bump itself is a Firestore
transaction: read-modify-write of the stats doc only). `rebuild()` recomputes
everything from the source collections and is exposed as a repair command.

Bump helpers accept domain objects (Task / Client / TimeEntry) or plain
dict views; `scope` is accepted for signature uniformity across routers and
is validated against the agency id.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from google.cloud.firestore_v1 import FieldFilter
from google.cloud.firestore_v1.transaction import Transaction

from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.stats import AgencyStats, month_stamp, week_stamp
from app.repositories.base import server_now

DOC_ID = "current"


def firestore_transactional(fn):
    """firebase_admin-backed transactional decorator (same as invites.py)."""
    from firebase_admin import firestore

    return firestore.transactional(fn)


def _task_view(obj: Any) -> dict[str, Any] | None:
    """Coerce a Task or a dict view into the {statusKey, ...} shape."""
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj
    return {
        "statusKey": getattr(obj, "status_key", None),
        "assigneeUid": getattr(obj, "assignee_uid", None),
        "clientId": getattr(obj, "client_id", None),
        "isDeleted": bool(getattr(obj, "is_deleted", False)),
    }


def _client_view(obj: Any) -> tuple[str | None, bool]:
    """Coerce a Client (or dict) into (status, isDeleted). None = absent."""
    if obj is None:
        return None, False
    if isinstance(obj, dict):
        return obj.get("status"), bool(obj.get("isDeleted"))
    return str(getattr(obj, "status", "") or ""), bool(getattr(obj, "is_deleted", False))


class StatsRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _doc(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("stats")
            .document(DOC_ID)
        )

    # ------------------------------------------------------------- read/write

    def get(self, agency_id: str) -> AgencyStats | None:
        snap = self._doc(agency_id).get()
        if not snap.exists:
            return None
        return AgencyStats.from_record(snap.to_dict() or {})

    def save(self, agency_id: str, stats: AgencyStats) -> None:
        stats.updated_at = server_now().isoformat()
        self._doc(agency_id).set(stats.to_record())

    def _mutate(self, agency_id: str, apply) -> AgencyStats:
        """Run `apply(stats)` inside a Firestore transaction (read-modify-write)."""
        doc = self._doc(agency_id)

        @firestore_transactional
        def _tx(transaction: Transaction) -> AgencyStats:
            snap = doc.get(transaction=transaction)
            stats = (
                AgencyStats.from_record(snap.to_dict() or {})
                if snap.exists
                else AgencyStats()
            )
            apply(stats)
            stats.updated_at = server_now().isoformat()
            transaction.set(doc, stats.to_record())
            return stats

        result: AgencyStats = _tx(self._db.transaction())
        return result

    # ------------------------------------------------------- reconcile helpers

    def apply_task_change(
        self,
        agency_id: str,
        *,
        before: Any = None,
        after: Any = None,
    ) -> None:
        """Fold a task mutation (create/move/patch/delete/restore) into stats.

        before/after are Task objects or dict views {statusKey, assigneeUid,
        clientId, isDeleted}; None means the task does not exist on that side.
        """
        before_v = _task_view(before)
        after_v = _task_view(after)

        def visible(view: dict[str, Any] | None) -> bool:
            return view is not None and not view.get("isDeleted")

        def active(view: dict[str, Any] | None) -> bool:
            return visible(view) and view is not None and view.get("statusKey") != "done"

        def apply(stats: AgencyStats) -> None:
            # totals
            stats.total_tasks += int(visible(after_v)) - int(visible(before_v))

            # by-status map (visible tasks only)
            if visible(before_v) and before_v is not None:
                key = str(before_v.get("statusKey") or "todo")
                stats.tasks_by_status[key] = max(0, stats.tasks_by_status.get(key, 0) - 1)
            if visible(after_v) and after_v is not None:
                key = str(after_v.get("statusKey") or "todo")
                stats.tasks_by_status[key] = stats.tasks_by_status.get(key, 0) + 1

            # workload per employee (active = visible && not done)
            for view, delta in ((before_v, -1), (after_v, 1)):
                if active(view) and view is not None:
                    uid = str(view.get("assigneeUid") or "")
                    if uid:
                        stats.workload[uid] = max(0, stats.workload.get(uid, 0) + delta)

            # per-client progress (visible tasks only; completed = done)
            for view, delta in ((before_v, -1), (after_v, 1)):
                if visible(view) and view is not None:
                    cid = str(view.get("clientId") or "")
                    if cid:
                        entry = stats.client_progress.setdefault(
                            cid, {"completed": 0, "total": 0}
                        )
                        entry["total"] = max(0, entry["total"] + delta)
                        if view.get("statusKey") == "done":
                            entry["completed"] = max(0, entry["completed"] + delta)

            # completed-this-week (entering/leaving done while visible)
            if visible(before_v) and visible(after_v) and before_v is not None and after_v is not None:
                if before_v.get("statusKey") != "done" and after_v.get("statusKey") == "done":
                    stats.completed_this_week += 1
                elif before_v.get("statusKey") == "done" and after_v.get("statusKey") != "done":
                    stats.completed_this_week = max(0, stats.completed_this_week - 1)
            elif visible(after_v) and after_v is not None and after_v.get("statusKey") == "done" and before_v is None:
                stats.completed_this_week += 1
            elif visible(before_v) and before_v is not None and before_v.get("statusKey") == "done" and after_v is None:
                stats.completed_this_week = max(0, stats.completed_this_week - 1)

            # prune zeroed buckets so the shape matches a fresh rebuild
            stats.tasks_by_status = {k: v for k, v in stats.tasks_by_status.items() if v > 0}
            stats.workload = {k: v for k, v in stats.workload.items() if v > 0}
            stats.client_progress = {
                k: v for k, v in stats.client_progress.items() if v.get("total", 0) > 0
            }

            stats.week_stamp = week_stamp()

        self._mutate(agency_id, apply)

    def apply_client_change(
        self,
        agency_id: str,
        *,
        before: Any = None,
        after: Any = None,
    ) -> None:
        """Fold a client create/update/delete/restore into client totals.

        before/after are Client objects or dicts; None = absent on that side.
        """
        b_status, b_deleted = _client_view(before)
        a_status, a_deleted = _client_view(after)

        def _visible(status: str | None, deleted: bool) -> bool:
            return status is not None and not deleted

        def apply(stats: AgencyStats) -> None:
            stats.total_clients += int(_visible(a_status, a_deleted)) - int(
                _visible(b_status, b_deleted)
            )
            stats.active_clients += int(
                _visible(a_status, a_deleted) and a_status == "active"
            ) - int(_visible(b_status, b_deleted) and b_status == "active")

        self._mutate(agency_id, apply)

    def apply_time_change(
        self,
        agency_id: str,
        *,
        before: Any = None,
        after: Any = None,
    ) -> None:
        """Fold a time-entry write into hoursThisMonth.

        before/after are TimeEntry objects (uid, date, hours) or None. Only
        entries dated in the current month touch the current counters (a
        cross-month date edit leaves prior months to their reset counters).
        """

        def hours_of(obj: Any) -> float:
            try:
                return float(getattr(obj, "hours", 0) or 0)
            except (TypeError, ValueError):
                return 0.0

        def in_current_month(obj: Any) -> bool:
            return str(getattr(obj, "date", "") or "")[:7] == month_stamp()

        delta = 0.0
        if before is not None and in_current_month(before):
            delta -= hours_of(before)
        if after is not None and in_current_month(after):
            delta += hours_of(after)
        if delta == 0.0:
            return

        def apply(stats: AgencyStats) -> None:
            if stats.month_stamp != month_stamp():
                stats.spend_this_month = 0.0
                stats.hours_this_month = 0.0
                stats.month_stamp = month_stamp()
            stats.hours_this_month = round(max(0.0, stats.hours_this_month + delta), 2)
            stats.week_stamp = week_stamp()

        self._mutate(agency_id, apply)

    def bump_counters(
        self,
        agency_id: str,
        *,
        spend_delta: float = 0.0,
        hours_delta: float = 0.0,
    ) -> None:
        """Month-window counters (metrics spend delta; hours rarely direct)."""

        def apply(stats: AgencyStats) -> None:
            if stats.month_stamp != month_stamp():
                # rollover: this delta belongs to the new period, counters reset
                stats.spend_this_month = 0.0
                stats.hours_this_month = 0.0
                stats.month_stamp = month_stamp()
            stats.spend_this_month = max(0.0, round(stats.spend_this_month + spend_delta, 2))
            stats.hours_this_month = max(0.0, round(stats.hours_this_month + hours_delta, 2))
            stats.week_stamp = week_stamp()

        self._mutate(agency_id, apply)

    # ---------------------------------------------------------------- rebuild

    def rebuild(self, agency_id: str) -> AgencyStats:
        """Full recompute from source collections (repair command)."""
        db_col = lambda name: (  # noqa: E731
            self._db.collection("agencies").document(agency_id).collection(name)
        )

        stats = AgencyStats()
        now = datetime.now(UTC)
        stats.week_stamp = week_stamp(now)
        stats.month_stamp = month_stamp(now)
        month_prefix = stats.month_stamp
        week_start = (now - timedelta(days=now.weekday())).date().isoformat()

        # clients
        for doc in db_col("clients").stream():
            data = doc.to_dict() or {}
            if data.get("isDeleted"):
                continue
            stats.total_clients += 1
            if data.get("status") == "active":
                stats.active_clients += 1

        # tasks
        for doc in db_col("tasks").stream():
            data = doc.to_dict() or {}
            if data.get("isDeleted"):
                continue
            status = str(data.get("statusKey") or "todo")
            stats.total_tasks += 1
            stats.tasks_by_status[status] = stats.tasks_by_status.get(status, 0) + 1
            assignee = str(data.get("assigneeUid") or "")
            if assignee and status != "done":
                stats.workload[assignee] = stats.workload.get(assignee, 0) + 1
            cid = str(data.get("clientId") or "")
            if cid:
                entry = stats.client_progress.setdefault(cid, {"completed": 0, "total": 0})
                entry["total"] += 1
                if status == "done":
                    entry["completed"] += 1
            completed_at = data.get("completedAt")
            completed_iso = (
                completed_at.isoformat() if isinstance(completed_at, datetime)
                else str(completed_at or "")
            )
            if status == "done" and completed_iso and completed_iso[:10] >= week_start:
                stats.completed_this_week += 1

        # time entries (this month)
        for doc in (
            db_col("timeEntries")
            .where(filter=FieldFilter("date", ">=", month_prefix))
            .where(filter=FieldFilter("date", "<=", month_prefix + "-31"))
            .stream()
        ):
            try:
                stats.hours_this_month += float((doc.to_dict() or {}).get("hours") or 0)
            except (TypeError, ValueError):
                pass
        stats.hours_this_month = round(stats.hours_this_month, 2)

        # metrics spend (this month)
        for doc in (
            db_col("metrics")
            .where(filter=FieldFilter("date", ">=", month_prefix))
            .where(filter=FieldFilter("date", "<=", month_prefix + "-31"))
            .stream()
        ):
            counters = (doc.to_dict() or {}).get("counters") or {}
            try:
                stats.spend_this_month += float(counters.get("spend") or 0)
            except (TypeError, ValueError):
                pass
        stats.spend_this_month = round(stats.spend_this_month, 2)

        self.save(agency_id, stats)
        return stats

    def get_or_rebuild(self, agency_id: str) -> AgencyStats:
        """Read the cached doc; rebuild on absence or period rollover."""
        stats = self.get(agency_id)
        if stats is None:
            return self.rebuild(agency_id)
        if stats.week_stamp != week_stamp() or stats.month_stamp != month_stamp():
            return self.rebuild(agency_id)
        return stats

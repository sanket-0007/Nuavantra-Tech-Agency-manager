"""Metric repository — manual rows, CSV batches, queries and aggregates.

Firestore layout: agencies/{aid}/metrics/{metricId}. Duplicate protection is
content-hash based (rowHash): re-importing the same row skips it instead of
double-counting. Batch undo deletes every row carrying one importBatchId.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.models.metric import METRIC_COUNTERS, MetricRecord, row_hash

COLLECTION = "metrics"


class MetricRepository:
    def __init__(self, client=None) -> None:
        self.client = client or get_firestore_client()

    def _col(self, agency_id: str):
        return self.client.collection("agencies").document(agency_id).collection(
            COLLECTION)

    # ------------------------------------------------------------ writes

    def create(
        self,
        agency_id: str,
        *,
        client_id: str,
        platform: str,
        date: str,
        counters: dict[str, float],
        category: str,
        source: str = "manual",
        created_by: str = "",
        import_batch_id: str | None = None,
        metric_id: str | None = None,
    ) -> tuple[MetricRecord, bool]:
        """Create one row. Returns (record, created) — created=False when the
        content hash already exists (duplicate skipped, not an error)."""
        digest = row_hash(agency_id, client_id, platform, date, counters)
        existing = (
            self._col(agency_id)
            .where(filter=FieldFilter("rowHash", "==", digest))
            .limit(1)
            .get()
        )
        if existing:
            return MetricRecord.from_record(existing[0].id, existing[0].to_dict()), False

        record = MetricRecord(
            id=metric_id or "",
            agency_id=agency_id,
            client_id=client_id,
            platform=platform,
            category=category,
            date=date,
            counters={k: float(counters.get(k, 0) or 0) for k in METRIC_COUNTERS},
            row_hash=digest,
            import_batch_id=import_batch_id,
            source=source,
            created_by=created_by,
            created_at=datetime.now(UTC).isoformat(),
        )
        record_id = metric_id or self._col(agency_id).document().id
        record.id = record_id
        self._col(agency_id).document(record_id).set(record.to_record())
        return record, True

    def delete(self, agency_id: str, metric_id: str) -> None:
        snap = self._col(agency_id).document(metric_id).get()
        if not snap.exists:
            raise AppError("METRIC_NOT_FOUND", "Metric not found.", 404)
        snap.reference.delete()

    def delete_batch(self, agency_id: str, import_batch_id: str) -> int:
        """Undo one CSV import: delete every row it created. Returns count."""
        docs = (
            self._col(agency_id)
            .where(filter=FieldFilter("importBatchId", "==", import_batch_id))
            .stream()
        )
        deleted = 0
        batch = self.client.batch()
        pending = 0
        for doc in docs:
            batch.delete(doc.reference)
            pending += 1
            deleted += 1
            if pending >= 400:
                batch.commit()
                batch = self.client.batch()
                pending = 0
        if pending:
            batch.commit()
        return deleted

    # ------------------------------------------------------------- reads

    def get(self, agency_id: str, metric_id: str) -> MetricRecord | None:
        snap = self._col(agency_id).document(metric_id).get()
        if not snap.exists:
            return None
        return MetricRecord.from_record(snap.id, snap.to_dict())

    def list_metrics(
        self,
        agency_id: str,
        *,
        client_id: str | None = None,
        platform: str | None = None,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[MetricRecord], str | None]:
        query = self._col(agency_id).order_by(
            "date", direction="DESCENDING"
        ).order_by("__name__", direction="DESCENDING")
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        if platform:
            query = query.where(filter=FieldFilter("platform", "==", platform))
        if category:
            query = query.where(filter=FieldFilter("category", "==", category))
        if date_from:
            query = query.where(filter=FieldFilter("date", ">=", date_from))
        if date_to:
            query = query.where(filter=FieldFilter("date", "<=", date_to))
        if cursor:
            cursor_doc = self._col(agency_id).document(cursor).get()
            if cursor_doc.exists:
                query = query.start_after(cursor_doc)
        page = list(query.limit(limit).get())
        items = [MetricRecord.from_record(d.id, d.to_dict()) for d in page]
        next_cursor = page[-1].id if len(page) == limit else None
        return items, next_cursor

    def list_batch(self, agency_id: str, import_batch_id: str) -> list[MetricRecord]:
        docs = (
            self._col(agency_id)
            .where(filter=FieldFilter("importBatchId", "==", import_batch_id))
            .stream()
        )
        return [MetricRecord.from_record(d.id, d.to_dict()) for d in docs]

    # --------------------------------------------------------- aggregates

    def aggregate(
        self,
        agency_id: str,
        *,
        client_id: str | None = None,
        platform: str | None = None,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        group_by: str = "day",  # day | month
    ) -> dict[str, Any]:
        """Server-side aggregation for trend + MoM + platform comparison charts.

        Pulls the filtered rows once and folds them in Python — Phase-3 volumes
        (≤ a few thousand rows per agency) are far below the point where a
        Firestore aggregation pipeline would pay off.
        """
        docs: list[Any] = []
        query = self._col(agency_id)
        if client_id:
            query = query.where(filter=FieldFilter("clientId", "==", client_id))
        if platform:
            query = query.where(filter=FieldFilter("platform", "==", platform))
        if category:
            query = query.where(filter=FieldFilter("category", "==", category))
        if date_from:
            query = query.where(filter=FieldFilter("date", ">=", date_from))
        if date_to:
            query = query.where(filter=FieldFilter("date", "<=", date_to))
        docs = list(query.stream())

        by_period: dict[str, dict[str, float]] = {}
        by_platform: dict[str, dict[str, float]] = {}
        by_month: dict[str, dict[str, float]] = {}
        for doc in docs:
            data = doc.to_dict()
            date = str(data.get("date") or "")
            period = date[:7] if group_by == "month" else date
            platform = str(data.get("platform") or "other")
            counters = data.get("counters") or {}
            for target in (by_period.setdefault(period, {}),
                           by_platform.setdefault(platform, {}),
                           by_month.setdefault(date[:7], {})):
                for key in METRIC_COUNTERS:
                    target[key] = target.get(key, 0.0) + float(counters.get(key, 0) or 0)

        def with_ratios(totals: dict[str, float]) -> dict[str, Any]:
            from app.models.metric import derive_ratios

            out: dict[str, Any] = dict(totals)
            out.update(derive_ratios(totals))
            return out

        months = sorted(by_month)
        mom: list[dict[str, Any]] = []
        for i, month in enumerate(months):
            entry: dict[str, Any] = {"month": month, "totals": with_ratios(by_month[month])}
            if i > 0:
                prev = by_month[months[i - 1]]
                cur = by_month[month]
                entry["momChangePct"] = {
                    key: (
                        round((cur.get(key, 0) - prev.get(key, 0)) / prev[key] * 100, 1)
                        if prev.get(key)
                        else None
                    )
                    for key in METRIC_COUNTERS
                }
            mom.append(entry)

        return {
            "trend": [
                {"period": p, **with_ratios(t)} for p, t in sorted(by_period.items())
            ],
            "byPlatform": [
                {"platform": p, **with_ratios(t)}
                for p, t in sorted(by_platform.items(),
                                   key=lambda kv: kv[1].get("spend", 0), reverse=True)
            ],
            "monthOverMonth": mom,
            "rowsScanned": len(docs),
        }

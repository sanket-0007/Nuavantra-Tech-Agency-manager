"""Platform settings + usage (top-level docs). Settings reads are TTL-cached
in-memory to protect the free-plan read quota."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter, Increment

from app.core.cache import TTLCache
from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.repositories.base import SCHEMA_VERSION, fetch_page, server_now

SETTINGS_CACHE = TTLCache[dict](ttl_seconds=60.0, max_entries=4)


class PlatformRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def get_settings(self) -> dict[str, Any]:
        cached = SETTINGS_CACHE.get("global")
        if cached is not None:
            return cached
        ref = self._db.collection("platformSettings").document("global")
        snap = ref.get()
        stored = snap.to_dict() if snap.exists else None
        # Defaults live only in code until the doc exists; persist them so the
        # first partial PATCH (which creates the doc) cannot drop these keys —
        # a missing defaultServices/defaultTemplates crashes the settings UI.
        defaults: dict[str, Any] = {
            "id": "global",
            "manualAgencyApproval": False,
            "signupsEnabled": True,
            "maintenanceBannerEnabled": False,
            "maintenanceBannerMessage": "",
            "usageWarningThresholdPct": 80,
            "defaultServices": [],
            "defaultTemplates": [],
            "schemaVersion": SCHEMA_VERSION,
        }
        if stored is None:
            doc = defaults
            ref.set(doc)
        elif any(key not in stored for key in defaults):
            doc = {**defaults, **stored}
            ref.set(doc, merge=True)
        else:
            doc = stored
        SETTINGS_CACHE.set("global", doc)
        return doc

    def update_settings(self, fields: dict[str, Any], *, actor_uid: str) -> dict[str, Any]:
        payload = {
            **fields,
            "id": "global",
            "updatedBy": actor_uid,
            "updatedAt": server_now(),
            "schemaVersion": SCHEMA_VERSION,
        }
        self._db.collection("platformSettings").document("global").set(payload, merge=True)
        SETTINGS_CACHE.clear()
        return self.get_settings()

    def get_usage(self, date: str) -> dict[str, Any] | None:
        snap = self._db.collection("platformUsage").document(date).get()
        return snap.to_dict() if snap.exists else None

    def count_clients(self, agency_id: str) -> int:
        """Bounded count for the platform detail page (metadata only)."""
        col = (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("clients")
            .where(filter=FieldFilter("isDeleted", "==", False))
            .limit(500)
        )
        return sum(1 for _ in col.stream())

    def count_collection_group(self, name: str) -> int:
        """Platform-wide count for a subcollection (clients / tasks)."""
        if name not in ("clients", "tasks"):
            raise ValueError(f"unsupported collection group: {name}")
        snap = self._db.collection_group(name).count().get()
        # google-cloud-firestore 2.x returns QueryResultsList[list[AggregationResult]]
        # (one inner list per result stream); older versions returned a flat list.
        results = [
            r for chunk in snap for r in (chunk if isinstance(chunk, list) else [chunk])
        ]
        if not results:
            return 0
        first = results[0]
        value = getattr(first, "value", None)
        if value is None:
            value = getattr(first, "count", None)
        return int(value) if value is not None else 0

    def bump_usage(self, date: str, *, requests: int, reads: int, writes: int) -> None:
        """Increment today's own counters (buffered by the usage flusher)."""
        if requests <= 0 and reads <= 0 and writes <= 0:
            return
        self._db.collection("platformUsage").document(date).set(
            {
                "date": date,
                "apiRequests": Increment(requests),
                "estimatedReads": Increment(reads),
                "estimatedWrites": Increment(writes),
                "updatedAt": server_now(),
            },
            merge=True,
        )

    # ---------------------------------------------------------- announcements
    def list_announcements(
        self, *, cursor: str | None = None, limit: int = 25, enabled_only: bool = False
    ) -> tuple[list[dict[str, Any]], str | None]:
        col = self._db.collection("platformAnnouncements")
        if enabled_only:
            col = col.where(filter=FieldFilter("enabled", "==", True))
        return fetch_page(
            col, cursor=cursor, limit=limit,
            builder=lambda d, i: {**d, "id": d.get("id", i)},
        )

    def create_announcement(self, data: dict[str, Any]) -> dict[str, Any]:
        ann_id = new_doc_id()
        record = {
            "id": ann_id,
            "createdAt": server_now(),
            "updatedAt": server_now(),
            "schemaVersion": SCHEMA_VERSION,
            **data,
        }
        self._db.collection("platformAnnouncements").document(ann_id).set(record)
        return record

    def update_announcement(self, ann_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        validate_doc_id(ann_id, field="announcementId")
        ref = self._db.collection("platformAnnouncements").document(ann_id)
        snap = ref.get()
        if not snap.exists:
            from app.core.errors import AppError

            raise AppError("NOT_FOUND", "Announcement not found.", 404)
        payload = {**fields, "updatedAt": server_now()}
        ref.update(payload)
        return {**(snap.to_dict() or {}), **payload, "id": ann_id}

    def delete_announcement(self, ann_id: str) -> None:
        validate_doc_id(ann_id, field="announcementId")
        ref = self._db.collection("platformAnnouncements").document(ann_id)
        if not ref.get().exists:
            from app.core.errors import AppError

            raise AppError("NOT_FOUND", "Announcement not found.", 404)
        ref.delete()

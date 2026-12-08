"""Platform settings + usage (top-level docs). Settings reads are TTL-cached
in-memory to protect the free-plan read quota."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.cache import TTLCache
from app.core.firebase import get_firestore_client
from app.repositories.base import SCHEMA_VERSION, server_now

SETTINGS_CACHE = TTLCache[dict](ttl_seconds=60.0, max_entries=4)


class PlatformRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def get_settings(self) -> dict[str, Any]:
        cached = SETTINGS_CACHE.get("global")
        if cached is not None:
            return cached
        snap = self._db.collection("platformSettings").document("global").get()
        doc = snap.to_dict() if snap.exists else None
        if doc is None:
            doc = {
                "id": "global",
                "manualAgencyApproval": False,
                "signupsEnabled": True,
                "maintenanceBannerEnabled": False,
                "maintenanceBannerMessage": "",
                "usageWarningThresholdPct": 80,
                "defaultServices": [],
                "schemaVersion": SCHEMA_VERSION,
            }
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

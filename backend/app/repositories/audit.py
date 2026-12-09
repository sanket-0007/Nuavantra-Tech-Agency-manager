"""Append-only audit logs: platformAuditLogs/{id} (top level) and
agencies/{agencyId}/activityLogs/{id} (tenant-scoped)."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.repositories.base import SCHEMA_VERSION, fetch_page, server_now


class AuditRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def append_platform(self, entry: dict[str, Any]) -> str:
        log_id = new_doc_id()
        payload = {
            "id": log_id,
            "createdAt": server_now(),
            "schemaVersion": SCHEMA_VERSION,
            **entry,
        }
        self._db.collection("platformAuditLogs").document(log_id).set(payload)
        return log_id

    def append_activity(self, agency_id: str, entry: dict[str, Any]) -> str:
        validate_doc_id(agency_id, field="agencyId")
        log_id = new_doc_id()
        payload = {
            "id": log_id,
            "agencyId": agency_id,
            "createdAt": server_now(),
            "schemaVersion": SCHEMA_VERSION,
            **entry,
        }
        self._db.collection("agencies").document(agency_id).collection("activityLogs").document(log_id).set(
            payload
        )
        return log_id

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 25, action: str | None = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        col = self._db.collection("platformAuditLogs")
        if action:
            col = col.where(filter=FieldFilter("action", "==", action))
        return fetch_page(col, cursor=cursor, limit=limit, builder=lambda d, i: {**d, "id": d.get("id", i)})

    def list_activity(
        self,
        agency_id: str,
        *,
        cursor: str | None = None,
        limit: int = 25,
        action: str | None = None,
        actor_uid: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        """Newest-first activity for one agency, optionally filtered.

        `action`/`actorUid` are equality filters backed by composites on
        (action, createdAt), (actorUid, createdAt) and the pair together.
        """
        validate_doc_id(agency_id, field="agencyId")
        col = self._db.collection("agencies").document(agency_id).collection("activityLogs")
        if action:
            col = col.where(filter=FieldFilter("action", "==", action))
        if actor_uid:
            col = col.where(filter=FieldFilter("actorUid", "==", actor_uid))
        return fetch_page(col, cursor=cursor, limit=limit, builder=lambda d, i: {**d, "id": d.get("id", i)})

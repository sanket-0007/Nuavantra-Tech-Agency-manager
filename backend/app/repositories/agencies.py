"""agencies/{agencyId} collection."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.repositories.base import SCHEMA_VERSION, fetch_page, server_now


class AgencyRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self):
        return self._db.collection("agencies")

    def get_by_id(self, agency_id: str) -> dict[str, Any] | None:
        validate_doc_id(agency_id, field="agencyId")
        snap = self._col().document(agency_id).get()
        return snap.to_dict() if snap.exists else None

    def create(self, data: dict[str, Any], *, agency_id: str | None = None) -> dict[str, Any]:
        aid = agency_id or new_doc_id()
        validate_doc_id(aid, field="agencyId")
        now = server_now()
        record = {
            "id": aid,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            "isDeleted": False,
            **data,
        }
        self._col().document(aid).set(record)
        return record

    def update(self, agency_id: str, fields: dict[str, Any]) -> None:
        validate_doc_id(agency_id, field="agencyId")
        self._col().document(agency_id).update({**fields, "updatedAt": server_now()})

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 25, status: str | None = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        col = self._col()
        query = col.where(filter=FieldFilter("status", "==", status)) if status else col
        items, next_cursor = fetch_page(
            query, cursor=cursor, limit=limit, builder=lambda d, i: {**d, "id": d.get("id", i)}
        )
        return items, next_cursor

    def soft_delete(self, agency_id: str, *, actor_uid: str) -> None:
        self.update(
            agency_id,
            {"isDeleted": True, "status": "deleted", "deletedAt": server_now(), "deletedBy": actor_uid},
        )


__all__ = ["AgencyRepository", "AppError"]

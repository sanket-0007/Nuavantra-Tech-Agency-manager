"""ServiceRepository — service catalogue, agency_id explicit on every call."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.service import Service
from app.repositories.base import fetch_page, server_now


class ServiceRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("services")

    def create(self, agency_id: str, data: dict[str, Any], *, service_id: str) -> Service:
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "createdAt": now,
            "updatedAt": now,
            "isDeleted": False,
            "schemaVersion": 1,
        }
        self._col(agency_id).document(service_id).set(record)
        return Service.from_record(service_id, record)

    def get(self, agency_id: str, service_id: str) -> Service | None:
        snap = self._col(agency_id).document(service_id).get()
        if not snap.exists:
            return None
        return Service.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, service_id: str) -> Service:
        service = self.get(agency_id, service_id)
        if service is None:
            raise AppError("SERVICE_NOT_FOUND", "Service not found.", 404)
        return service

    def update(self, agency_id: str, service_id: str, changes: dict[str, Any]) -> Service:
        payload = {**changes, "updatedAt": server_now()}
        self._col(agency_id).document(service_id).update(payload)
        return self.require(agency_id, service_id)

    def soft_delete(self, agency_id: str, service_id: str) -> None:
        self._col(agency_id).document(service_id).update(
            {"isDeleted": True, "updatedAt": server_now()}
        )

    def list(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        include_deleted: bool = False,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[Service], str | None]:
        col = self._col(agency_id)
        query: Any = col.where(filter=FieldFilter("agencyId", "==", agency_id))
        if not include_deleted:
            query = query.where(filter=FieldFilter("isDeleted", "==", False))
        if status:
            query = query.where(filter=FieldFilter("status", "==", status))
        return fetch_page(
            query, cursor=cursor, limit=limit,
            builder=lambda data, id_: Service.from_record(id_, data),
        )

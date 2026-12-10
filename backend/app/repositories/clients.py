"""ClientRepository — every method takes agency_id explicitly (tenant isolation)."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.client import Client
from app.repositories.base import fetch_page, server_now


class ClientRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("clients")

    def create(self, agency_id: str, data: dict[str, Any], *, client_id: str) -> Client:
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "createdAt": now,
            "updatedAt": now,
            "deletedAt": None,
            "deletedBy": None,
            "isDeleted": False,
            "schemaVersion": 1,
        }
        self._col(agency_id).document(client_id).set(record)
        return Client.from_record(client_id, record)

    def get(self, agency_id: str, client_id: str) -> Client | None:
        snap = self._col(agency_id).document(client_id).get()
        if not snap.exists:
            return None
        return Client.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, client_id: str) -> Client:
        client = self.get(agency_id, client_id)
        if client is None:
            raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
        return client

    def update(self, agency_id: str, client_id: str, changes: dict[str, Any]) -> Client:
        payload = {**changes, "updatedAt": server_now()}
        self._col(agency_id).document(client_id).update(payload)
        return self.require(agency_id, client_id)

    def soft_delete(self, agency_id: str, client_id: str, *, actor_uid: str) -> None:
        self._col(agency_id).document(client_id).update(
            {"isDeleted": True, "deletedAt": server_now(), "deletedBy": actor_uid,
             "updatedAt": server_now()}
        )

    def restore(self, agency_id: str, client_id: str) -> None:
        self._col(agency_id).document(client_id).update(
            {"isDeleted": False, "deletedAt": None, "deletedBy": None,
             "updatedAt": server_now()}
        )

    def list(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        cursor: str | None = None,
        limit: int = 25,
    ) -> tuple[list[Client], str | None]:
        col = self._col(agency_id)
        query: Any = col.where(filter=FieldFilter("agencyId", "==", agency_id))
        if not include_deleted:
            query = query.where(filter=FieldFilter("isDeleted", "==", False))
        if status:
            query = query.where(filter=FieldFilter("status", "==", status))
        if q:
            # Prefix search on the nameLower shadow field.
            query = (
                query.where(filter=FieldFilter("nameLower", ">=", q.lower()))
                .where(filter=FieldFilter("nameLower", "<=", q.lower() + "\uf8ff"))
            )
            docs = list(query.limit(limit).stream())
            return [Client.from_record(d.id, d.to_dict() or {}) for d in docs], None
        return fetch_page(
            query, cursor=cursor, limit=limit,
            builder=lambda data, id_: Client.from_record(id_, data),
        )

    def count_active(self, agency_id: str) -> int:
        col = self._col(agency_id)
        snaps = (
            col.where(filter=FieldFilter("agencyId", "==", agency_id))
            .where(filter=FieldFilter("isDeleted", "==", False))
            .limit(500)
            .stream()
        )
        return sum(1 for _ in snaps)

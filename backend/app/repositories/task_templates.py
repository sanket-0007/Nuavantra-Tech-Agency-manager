"""TaskTemplateRepository — agency-scoped task blueprints."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.models.task_template import TaskTemplate
from app.repositories.base import fetch_page, server_now


class TaskTemplateRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("taskTemplates")
        )

    def create(self, agency_id: str, data: dict[str, Any], *, template_id: str) -> TaskTemplate:
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": 1,
        }
        self._col(agency_id).document(template_id).set(record)
        return TaskTemplate.from_record(template_id, record)

    def get(self, agency_id: str, template_id: str) -> TaskTemplate | None:
        snap = self._col(agency_id).document(template_id).get()
        if not snap.exists:
            return None
        return TaskTemplate.from_record(snap.id, snap.to_dict() or {})

    def require(self, agency_id: str, template_id: str) -> TaskTemplate:
        found = self.get(agency_id, template_id)
        if found is None:
            raise AppError("TEMPLATE_NOT_FOUND", "Template not found.", 404)
        return found

    def update(self, agency_id: str, template_id: str, changes: dict[str, Any]) -> TaskTemplate:
        self._col(agency_id).document(template_id).update(
            {**changes, "updatedAt": server_now()}
        )
        return self.require(agency_id, template_id)

    def delete(self, agency_id: str, template_id: str) -> None:
        self._col(agency_id).document(template_id).delete()

    def list(
        self, agency_id: str, *, cursor: str | None = None, limit: int = 50
    ) -> tuple[list[TaskTemplate], str | None]:
        col = self._col(agency_id)
        query = col.where(filter=FieldFilter("agencyId", "==", agency_id))
        return fetch_page(
            query, cursor=cursor, limit=limit,
            builder=lambda data, id_: TaskTemplate.from_record(id_, data),
        )

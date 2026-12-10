"""users/{uid} collection."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.repositories.base import SCHEMA_VERSION, fetch_page, server_now


class UserRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self):
        return self._db.collection("users")

    def get_by_uid(self, uid: str) -> dict[str, Any] | None:
        validate_doc_id(uid, field="uid")
        snap = self._col().document(uid).get()
        return snap.to_dict() if snap.exists else None

    def create(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        validate_doc_id(uid, field="uid")
        now = server_now()
        record = {
            "id": uid,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            "isDeleted": False,
            **data,
        }
        self._col().document(uid).set(record)
        return record

    def update(self, uid: str, fields: dict[str, Any]) -> None:
        validate_doc_id(uid, field="uid")
        payload = {**fields, "updatedAt": server_now()}
        self._col().document(uid).update(payload)

    def list_by_agency(
        self, agency_id: str, *, cursor: str | None = None, limit: int = 25
    ) -> tuple[list[dict[str, Any]], str | None]:
        validate_doc_id(agency_id, field="agencyId")
        base = self._col().where(filter=FieldFilter("agencyId", "==", agency_id))
        items, next_cursor = fetch_page(
            base, cursor=cursor, limit=limit, builder=lambda d, i: {**d, "id": d.get("id", i)}
        )
        return items, next_cursor

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 50
    ) -> tuple[list[dict[str, Any]], str | None]:
        """All users (platform panel, basic directory only)."""
        return fetch_page(
            self._col(), cursor=cursor, limit=limit,
            builder=lambda d, i: {**d, "id": d.get("uid", i)},
        )

    def count_all(self) -> int:
        return sum(1 for _ in self._col().limit(5000).stream())

    def count_disabled(self) -> int:
        return sum(
            1
            for _ in self._col()
            .where(filter=FieldFilter("disabled", "==", True))
            .limit(5000)
            .stream()
        )

    def count_by_agency(self, agency_id: str) -> int:
        validate_doc_id(agency_id, field="agencyId")
        # Small agencies: bounded count via streamed query (free-plan aware: capped scan).
        snaps = self._col().where(filter=FieldFilter("agencyId", "==", agency_id)).limit(500).stream()
        return sum(1 for _ in snaps)

    def set_notification_prefs(self, uid: str, prefs: dict[str, Any]) -> None:
        """Upsert the caller's own notification switches (merge, no overwrite)."""
        validate_doc_id(uid, field="uid")
        self._col().document(uid).set(
            {"notificationPrefs": prefs, "updatedAt": server_now()}, merge=True
        )

    def touch_login(self, uid: str) -> None:
        self.update(uid, {"lastLoginAt": server_now()})

    def touch_logout(self, uid: str) -> None:
        self.update(uid, {"lastLogoutAt": server_now()})

"""Notifications — `agencies/{agencyId}/notifications/{id}` (brief §6).

Recipient-scoped inbox; the recipient's browser subscribes read-only through
the Firestore SDK (rules path #2). All writes (including read flags) go
through the backend.
"""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import new_doc_id, validate_doc_id
from app.repositories.base import server_now


class NotificationRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return (
            self._db.collection("agencies")
            .document(agency_id)
            .collection("notifications")
        )

    def create(
        self,
        agency_id: str,
        *,
        recipient_id: str,
        type: str,
        title: str,
        body: str = "",
        link: str | None = None,
        actor_uid: str | None = None,
    ) -> dict[str, Any]:
        if not recipient_id:
            raise ValueError("notification needs a recipient")
        nid = new_doc_id()
        record = {
            "recipientId": recipient_id,
            "type": type,
            "title": title[:200],
            "body": body[:500],
            "link": link,
            "actorUid": actor_uid,
            "read": False,
            "createdAt": server_now(),
        }
        self._col(agency_id).document(nid).set(record)
        return {"id": nid, **record}

    def list_for(
        self,
        agency_id: str,
        recipient_id: str,
        *,
        unread_only: bool = False,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        col = self._col(agency_id)
        query = col.where(filter=FieldFilter("recipientId", "==", recipient_id))
        if unread_only:
            query = query.where(filter=FieldFilter("read", "==", False))
        query = query.order_by("createdAt", direction="DESCENDING").limit(limit)
        return [{"id": d.id, **(d.to_dict() or {})} for d in query.stream()]

    def unread_count(self, agency_id: str, recipient_id: str) -> int:
        col = self._col(agency_id)
        snaps = (
            col.where(filter=FieldFilter("recipientId", "==", recipient_id))
            .where(filter=FieldFilter("read", "==", False))
            .limit(500)
            .stream()
        )
        return sum(1 for _ in snaps)

    def mark_read(self, agency_id: str, recipient_id: str, notification_id: str) -> None:
        ref = self._col(agency_id).document(notification_id)
        snap = ref.get()
        if not snap.exists:
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", 404)
        data = snap.to_dict() or {}
        if data.get("recipientId") != recipient_id:
            # cross-tenant / cross-user: indistinguishable from missing
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", 404)
        ref.update({"read": True})

    def mark_all_read(self, agency_id: str, recipient_id: str) -> int:
        pending = self.list_for(agency_id, recipient_id, unread_only=True, limit=500)
        for row in pending:
            self._col(agency_id).document(row["id"]).update({"read": True})
        return len(pending)

"""Presence — `agencies/{agencyId}/presence/{uid}` (live team board, brief §6).

Written ONLY by the backend API; the owner's browser subscribes read-only
through the Firestore SDK (rules path #1).
"""

from __future__ import annotations

from typing import Any

from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.repositories.base import server_now

PRESENCE_STATUSES = ("working", "paused", "offline")


class PresenceRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self, agency_id: str):
        validate_doc_id(agency_id, field="agencyId")
        return self._db.collection("agencies").document(agency_id).collection("presence")

    def set_status(
        self,
        agency_id: str,
        uid: str,
        *,
        status: str,
        display_name: str | None = None,
        task_id: str | None = None,
    ) -> dict[str, Any]:
        if status not in PRESENCE_STATUSES:
            raise ValueError(f"invalid presence status: {status}")
        payload = {
            "uid": uid,
            "status": status,
            "updatedAt": server_now(),
            "displayName": display_name,
            "taskId": task_id,
        }
        self._col(agency_id).document(uid).set(payload, merge=True)
        return payload

    def list_agency(self, agency_id: str) -> list[dict[str, Any]]:
        docs = list(self._col(agency_id).limit(500).stream())
        rows = []
        for d in docs:
            data = d.to_dict() or {}
            rows.append({**data, "uid": data.get("uid", d.id)})
        rows.sort(key=lambda r: str(r.get("updatedAt") or ""), reverse=True)
        return rows

    def get(self, agency_id: str, uid: str) -> dict[str, Any] | None:
        snap = self._col(agency_id).document(uid).get()
        if not snap.exists:
            return None
        data = snap.to_dict() or {}
        return {**data, "uid": data.get("uid", uid)}

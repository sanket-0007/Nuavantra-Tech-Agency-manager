"""invites/{sha256(token)} collection — raw tokens are never stored."""

from __future__ import annotations

from typing import Any

from google.cloud.firestore_v1 import FieldFilter

from app.core.errors import AppError
from app.core.firebase import get_firestore_client
from app.core.ids import validate_doc_id
from app.repositories.base import SCHEMA_VERSION, fetch_page, server_now


class InviteRepository:
    def __init__(self, client: Any = None) -> None:
        self._db = client or get_firestore_client()

    def _col(self):
        return self._db.collection("invites")

    def get_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        validate_doc_id(token_hash, field="token hash")
        snap = self._col().document(token_hash).get()
        return snap.to_dict() if snap.exists else None

    def get(self, invite_id: str, *, agency_id: str) -> dict[str, Any] | None:
        """Scoped read: an invite is only visible inside its own agency."""
        validate_doc_id(invite_id, field="inviteId")
        snap = self._col().document(invite_id).get()
        if not snap.exists:
            return None
        doc = snap.to_dict() or {}
        if doc.get("agencyId") != agency_id:
            return None  # cross-tenant: treated as not found
        return doc

    def create(self, token_hash: str, data: dict[str, Any]) -> dict[str, Any]:
        validate_doc_id(token_hash, field="token hash")
        now = server_now()
        record = {
            "id": token_hash,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            **data,
        }
        self._col().document(token_hash).set(record)
        return record

    def list_by_agency(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        cursor: str | None = None,
        limit: int = 25,
    ) -> tuple[list[dict[str, Any]], str | None]:
        validate_doc_id(agency_id, field="agencyId")
        col = self._col().where(filter=FieldFilter("agencyId", "==", agency_id))
        if status:
            col = col.where(filter=FieldFilter("status", "==", status))
        items, next_cursor = fetch_page(
            col, cursor=cursor, limit=limit, builder=lambda d, i: {**d, "id": d.get("id", i)}
        )
        return items, next_cursor

    def consume(self, token_hash: str, *, uid: str, agency_id: str) -> dict[str, Any]:
        """Atomically mark the invite used (single-use, transactional)."""
        doc_ref = self._col().document(token_hash)

        @firestore_transactional
        def _tx(transaction):
            snap = doc_ref.get(transaction=transaction)
            if not snap.exists:
                raise AppError("INVITE_NOT_FOUND", "This invite link is invalid or has expired.", 404)
            doc = snap.to_dict() or {}
            if doc.get("status") != "pending":
                raise AppError("INVITE_NOT_USABLE", "This invite link is invalid or has expired.", 410)
            if doc.get("agencyId") != agency_id:
                raise AppError("INVITE_NOT_USABLE", "This invite link is invalid or has expired.", 410)
            now = server_now()
            transaction.update(
                doc_ref,
                {
                    "status": "used",
                    "usedBy": uid,
                    "usedAt": now,
                    "updatedAt": now,
                    "schemaVersion": SCHEMA_VERSION,
                },
            )
            return {**doc, "status": "used", "usedBy": uid, "usedAt": now}

        result: dict[str, Any] = _tx(self._db.transaction())
        return result

    def revoke(self, invite_id: str, *, agency_id: str) -> dict[str, Any]:
        validate_doc_id(invite_id, field="inviteId")
        doc_ref = self._col().document(invite_id)

        @firestore_transactional
        def _tx(transaction):
            snap = doc_ref.get(transaction=transaction)
            if not snap.exists:
                raise AppError("INVITE_NOT_FOUND", "Invite not found.", 404)
            doc = snap.to_dict() or {}
            if doc.get("agencyId") != agency_id:
                raise AppError("INVITE_NOT_FOUND", "Invite not found.", 404)  # tenant isolation
            if doc.get("status") != "pending":
                raise AppError("INVITE_NOT_USABLE", "Only pending invites can be revoked.", 409)
            now = server_now()
            transaction.update(
                doc_ref, {"status": "revoked", "revokedAt": now, "updatedAt": now}
            )
            return {**doc, "status": "revoked", "revokedAt": now}

        result: dict[str, Any] = _tx(self._db.transaction())
        return result


def firestore_transactional(fn):
    from firebase_admin import firestore

    return firestore.transactional(fn)

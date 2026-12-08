"""Repository base: cursor pagination, server timestamps, id helpers.

No route handler ever talks to Firestore directly — only repositories do, and every
tenant-scoped repository function receives agency_id explicitly.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from firebase_admin import firestore

from app.core.errors import AppError
from app.core.ids import DOC_ID_RE, validate_doc_id

SCHEMA_VERSION = 1


def server_now() -> datetime:
    return datetime.now(UTC)


def encode_cursor(doc_id: str) -> str:
    return base64.urlsafe_b64encode(doc_id.encode()).decode()


def decode_cursor(cursor: str | None) -> str | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
    except Exception as exc:
        raise AppError("INVALID_CURSOR", "Invalid pagination cursor.", 422) from exc
    if not DOC_ID_RE.match(raw):
        raise AppError("INVALID_CURSOR", "Invalid pagination cursor.", 422)
    return raw


def fetch_page(
    collection: Any,
    *,
    cursor: str | None,
    limit: int,
    builder: Callable[[dict[str, Any], str], Any],
    order_field: str = "createdAt",
    descending: bool = True,
) -> tuple[list[Any], str | None]:
    """Cursor-paginated read (default 25, max 100 — never unbounded)."""
    query = collection.order_by(
        order_field, direction=firestore.Query.DESCENDING if descending else firestore.Query.ASCENDING
    )
    last_id = decode_cursor(cursor)
    if last_id:
        # `collection` may be a CollectionReference or a filtered Query — only the
        # former has .document(); resolve the anchor snapshot accordingly.
        if hasattr(collection, "document"):
            ref = collection.document(last_id)
        else:  # Query → underlying CollectionReference lives on _parent
            ref = collection._parent.document(last_id)  # noqa: SLF001
        snapshot = ref.get()
        if not snapshot.exists:
            raise AppError("INVALID_CURSOR", "Invalid pagination cursor.", 422)
        query = query.start_after(snapshot)
    docs = list(query.limit(limit).stream())
    items = [builder(d.to_dict() or {}, d.id) for d in docs]
    next_cursor = encode_cursor(docs[-1].id) if len(docs) == limit else None
    return items, next_cursor


def doc_id_of(value: str, *, field: str = "id") -> str:
    return validate_doc_id(value, field=field)


__all__ = [
    "SCHEMA_VERSION",
    "server_now",
    "encode_cursor",
    "decode_cursor",
    "fetch_page",
    "doc_id_of",
]

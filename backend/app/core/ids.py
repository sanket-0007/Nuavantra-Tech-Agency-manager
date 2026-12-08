"""Server-generated document IDs + path-parameter validation (injection safety)."""

from __future__ import annotations

import re
import secrets

from app.core.errors import AppError

# Firestore doc IDs we accept from clients (path params): safe charset, bounded length.
DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def new_doc_id() -> str:
    """Server-generated, non-guessable document id (24 hex chars)."""
    return secrets.token_hex(12)


def validate_doc_id(value: str, *, field: str = "id") -> str:
    if not DOC_ID_RE.match(value or ""):
        raise AppError("INVALID_ID", f"Invalid {field}.", 422)
    return value

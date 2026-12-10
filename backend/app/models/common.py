"""Shared Pydantic base: extra fields forbidden everywhere (strict payloads)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    """All request/response models inherit this: no unknown fields, trimmed strings."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RecordModel(StrictModel):
    """Base for Firestore-backed records (server-generated fields)."""

    id: str = ""
    agencyId: str | None = None
    createdBy: str | None = None
    createdAt: datetime | None = None
    updatedAt: datetime | None = None
    schemaVersion: int = Field(default=1, ge=1)


class SoftDeleteMixin(StrictModel):
    isDeleted: bool = False
    deletedAt: datetime | None = None
    deletedBy: str | None = None


class CursorQuery(StrictModel):
    """Standard pagination input (cursor pagination everywhere — free plan)."""

    cursor: str | None = Field(default=None, max_length=512)
    limit: int = Field(default=25, ge=1, le=100)

"""Task & Board request schemas (Pydantic v2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

PriorityLiteral = Literal["low", "medium", "high", "urgent"]
RecurrenceLiteral = Literal["daily", "weekly", "monthly", "none"]
STATUS_KEY_RE = r"^[a-z][a-z0-9_]{0,39}$"
STATUS_COLORS = ("slate", "blue", "amber", "emerald", "red", "violet", "cyan", "rose")


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=8000)
    statusKey: str | None = Field(default=None, pattern=STATUS_KEY_RE)
    clientId: str | None = None
    serviceId: str | None = None
    assigneeUid: str | None = None
    priority: PriorityLiteral = "medium"
    dueDate: str | None = None
    labels: list[str] = Field(default_factory=list, max_length=20)
    recurrence: RecurrenceLiteral = "none"

    @field_validator("dueDate")
    @classmethod
    def _due(cls, v: str | None) -> str | None:
        if not v:
            return None
        from datetime import date

        date.fromisoformat(v)  # raises ValueError → 422
        return v

    @field_validator("labels")
    @classmethod
    def _labels(cls, v: list[str]) -> list[str]:
        return [x.strip()[:40] for x in v if x.strip()][:20]


class TaskUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=8000)
    statusKey: str | None = Field(default=None, pattern=STATUS_KEY_RE)
    clientId: str | None = None
    serviceId: str | None = None
    assigneeUid: str | None = None
    priority: PriorityLiteral | None = None
    dueDate: str | None = None
    labels: list[str] | None = Field(default=None, max_length=20)
    recurrence: RecurrenceLiteral | None = None
    expectedVersion: int | None = Field(default=None, ge=1)

    @field_validator("dueDate")
    @classmethod
    def _due(cls, v: str | None) -> str | None:
        if not v:
            return None
        from datetime import date

        date.fromisoformat(v)
        return v


class TaskMove(BaseModel):
    model_config = ConfigDict(extra="forbid")

    statusKey: str = Field(pattern=STATUS_KEY_RE)
    position: float | None = None
    expectedVersion: int | None = Field(default=None, ge=1)


class TaskAssign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    assigneeUid: str | None = None


class BulkAssign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    taskIds: list[str] = Field(min_length=1, max_length=100)
    assigneeUid: str | None = None


class CommentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=1, max_length=4000)


class ChecklistReplace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[dict[str, Any]] = Field(default_factory=list, max_length=200)


class StatusCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(pattern=STATUS_KEY_RE)
    label: str = Field(min_length=1, max_length=40)
    color: str = "slate"

    @field_validator("color")
    @classmethod
    def _color(cls, v: str) -> str:
        if v not in STATUS_COLORS:
            raise ValueError(f"color must be one of {', '.join(STATUS_COLORS)}")
        return v


class StatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=40)
    color: str | None = None

    @field_validator("color")
    @classmethod
    def _color(cls, v: str | None) -> str | None:
        if v is not None and v not in STATUS_COLORS:
            raise ValueError(f"color must be one of {', '.join(STATUS_COLORS)}")
        return v


class StatusReorder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keys: list[str] = Field(min_length=1, max_length=10)


class TemplateCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=300)
    description: str = Field(default="", max_length=8000)
    priority: PriorityLiteral = "medium"
    statusKey: str = Field(default="todo", pattern=STATUS_KEY_RE)
    labels: list[str] = Field(default_factory=list, max_length=20)
    checklist: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    serviceId: str | None = None

    @field_validator("checklist")
    @classmethod
    def _checklist(cls, v: list[dict[str, Any]]) -> list[dict[str, Any]]:
        cleaned = [
            {"text": str(it.get("text", "")).strip()[:500], "done": False}
            for it in v
            if str(it.get("text", "")).strip()
        ][:200]
        return cleaned


class TemplateUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=8000)
    priority: PriorityLiteral | None = None
    statusKey: str | None = Field(default=None, pattern=STATUS_KEY_RE)
    labels: list[str] | None = Field(default=None, max_length=20)
    checklist: list[dict[str, Any]] | None = Field(default=None, max_length=200)
    serviceId: str | None = None


class TaskFromTemplate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    templateId: str
    titleOverride: str | None = Field(default=None, min_length=1, max_length=300)

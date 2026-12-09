"""Finance schemas — invoices + retainer (brief §17.5)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.metric import validate_date

StatusLiteral = Literal["draft", "sent", "paid"]


class InvoiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clientId: str = Field(min_length=1, max_length=128)
    amount: float = Field(gt=0, le=10_000_000)
    issueDate: str
    dueDate: str
    status: StatusLiteral = "draft"
    notes: str = Field(default="", max_length=2000)

    @field_validator("issueDate", "dueDate")
    @classmethod
    def _date(cls, v: str) -> str:
        return validate_date(v)


class InvoiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clientId: str | None = Field(default=None, min_length=1, max_length=128)
    amount: float | None = Field(default=None, gt=0, le=10_000_000)
    issueDate: str | None = None
    dueDate: str | None = None
    status: StatusLiteral | None = None
    notes: str | None = Field(default=None, max_length=2000)

    @field_validator("issueDate", "dueDate")
    @classmethod
    def _date(cls, v: str | None) -> str | None:
        return validate_date(v) if v is not None else None


class RetainerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    retainerMonthly: float = Field(ge=0, le=10_000_000)

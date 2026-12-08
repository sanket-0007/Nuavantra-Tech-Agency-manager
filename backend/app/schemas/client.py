"""Client & Service request/response schemas (Pydantic v2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.urls import validate_safe_url

StatusLiteral = Literal["prospect", "active", "on_hold", "churned"]
ServiceStatusLiteral = Literal["active", "inactive"]


class BrandKitIn(BaseModel):
    """Per-client brand kit: logos, colour palette, fonts, guidelines."""

    model_config = ConfigDict(extra="forbid")

    logoUrl: str | None = None
    colors: list[str] = Field(default_factory=list, max_length=20)
    fonts: list[str] = Field(default_factory=list, max_length=10)
    guidelines: str = ""

    @field_validator("logoUrl")
    @classmethod
    def _logo(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        return validate_safe_url(v)

    @field_validator("colors")
    @classmethod
    def _colors(cls, v: list[str]) -> list[str]:
        import re

        for c in v:
            if not re.fullmatch(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", c):
                raise ValueError(f"Invalid colour '{c}' — use hex like #1a2b3c")
        return v


class ClientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    status: StatusLiteral = "prospect"
    ownerId: str | None = None
    brandKit: BrandKitIn | None = None
    notes: str = Field(default="", max_length=4000)


class ClientUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    status: StatusLiteral | None = None
    ownerId: str | None = None
    brandKit: BrandKitIn | None = None
    notes: str | None = Field(default=None, max_length=4000)


class ClientOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    status: str
    ownerId: str | None = None
    brandKit: dict = Field(default_factory=dict)
    notes: str = ""
    createdAt: object = None
    updatedAt: object = None
    isDeleted: bool = False


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=4000)
    defaultRatePerHour: float | None = Field(default=None, ge=0, le=1_000_000)
    status: ServiceStatusLiteral = "active"


class ServiceUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    defaultRatePerHour: float | None = Field(default=None, ge=0, le=1_000_000)
    status: ServiceStatusLiteral | None = None


class ServiceOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    description: str = ""
    defaultRatePerHour: float | None = None
    status: str = "active"
    createdAt: object = None
    updatedAt: object = None

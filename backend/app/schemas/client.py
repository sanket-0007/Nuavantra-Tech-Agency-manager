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


# Kinds of live links an agency keeps per client (brief §17.3).
LIVE_LINK_KINDS = (
    "meta_ads", "google_ads", "ga4", "search_console", "pagespeed",
    "instagram", "facebook", "linkedin", "tiktok", "youtube",
    "drive", "canva", "figma", "other",
)


class LiveLinkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str = Field(min_length=1, max_length=80)
    url: str = Field(min_length=1, max_length=2048)
    kind: str = "other"

    @field_validator("kind")
    @classmethod
    def _kind(cls, v: str) -> str:
        if v not in LIVE_LINK_KINDS:
            raise ValueError(f"kind must be one of {', '.join(LIVE_LINK_KINDS)}")
        return v


class LiveLinkOut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str
    url: str
    kind: str
    addedBy: str | None = None
    addedAt: object = None


class ClientOut(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    status: str
    ownerId: str | None = None
    brandKit: dict = Field(default_factory=dict)
    notes: str = ""
    liveLinks: list[dict] = Field(default_factory=list)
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

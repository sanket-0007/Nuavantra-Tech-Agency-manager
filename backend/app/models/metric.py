"""Metric records — ad / web / SEO / social performance rows (brief §17.2).

Raw counters only (impressions, clicks, spend, …). Derived ratios (CTR, CPC,
CPM, CPL, ROAS) are computed server-side at read time so a stored record can
never disagree with its own maths.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

# category: ad | web | seo | social — what kind of performance this row tracks.
METRIC_CATEGORIES = ("ad", "web", "seo", "social")

# Platforms an agency may log (no paid APIs — manual/CSV only in Phase 3).
METRIC_PLATFORMS = (
    "meta_ads",
    "google_ads",
    "ga4",
    "search_console",
    "pagespeed",
    "instagram",
    "facebook",
    "linkedin",
    "tiktok",
    "youtube",
    "other",
)

# Raw counter columns accepted on a row (all optional, all >= 0).
METRIC_COUNTERS = (
    "impressions",
    "clicks",
    "spend",
    "conversions",
    "leads",
    "revenue",
    "sessions",
)

# Platform → default category (used when a CSV row omits the category column).
PLATFORM_CATEGORY = {
    "meta_ads": "ad",
    "google_ads": "ad",
    "ga4": "web",
    "search_console": "seo",
    "pagespeed": "web",
    "instagram": "social",
    "facebook": "social",
    "linkedin": "social",
    "tiktok": "social",
    "youtube": "social",
    "other": "ad",
}


def _num(value: Any) -> float:
    """Coerce a stored counter to float (Firestore may hand back int)."""
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def derive_ratios(counters: dict[str, Any]) -> dict[str, float | None]:
    """Server-calculated CTR / CPC / CPM / CPL / ROAS from raw counters.

    Division by zero yields None (rendered as “—”), never a crash or Infinity.
    """
    impressions = _num(counters.get("impressions"))
    clicks = _num(counters.get("clicks"))
    spend = _num(counters.get("spend"))
    leads = _num(counters.get("leads"))
    revenue = _num(counters.get("revenue"))
    return {
        "ctr": (clicks / impressions * 100) if impressions > 0 else None,
        "cpc": (spend / clicks) if clicks > 0 else None,
        "cpm": (spend / impressions * 1000) if impressions > 0 else None,
        "cpl": (spend / leads) if leads > 0 else None,
        "roas": (revenue / spend) if spend > 0 else None,
    }


def row_hash(agency_id: str, client_id: str, platform: str, date: str,
             counters: dict[str, Any]) -> str:
    """Stable content hash for duplicate protection across imports.

    Same agency+client+platform+date+counters ⇒ same hash ⇒ skipped on re-import.
    """
    payload = "|".join(
        [
            agency_id,
            client_id,
            platform,
            date,
            *(f"{k}={_num(counters.get(k)):.6f}" for k in METRIC_COUNTERS),
        ]
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


@dataclass(slots=True)
class MetricRecord:
    id: str
    agency_id: str
    client_id: str
    platform: str
    category: str
    date: str  # YYYY-MM-DD (the metric day, not the import time)
    counters: dict[str, float] = field(default_factory=dict)
    row_hash: str = ""
    import_batch_id: str | None = None
    source: str = "manual"  # manual | csv | connector
    created_by: str = ""
    created_at: str = ""
    schema_version: int = 1

    def ratios(self) -> dict[str, float | None]:
        return derive_ratios(self.counters)

    @classmethod
    def from_record(cls, doc_id: str, data: dict[str, Any]) -> MetricRecord:
        counters = {
            k: _num((data.get("counters") or {}).get(k)) for k in METRIC_COUNTERS
        }
        created = data.get("createdAt")
        if isinstance(created, datetime):
            created = created.isoformat()
        return cls(
            id=doc_id,
            agency_id=str(data.get("agencyId") or ""),
            client_id=str(data.get("clientId") or ""),
            platform=str(data.get("platform") or "other"),
            category=str(data.get("category") or PLATFORM_CATEGORY.get(
                str(data.get("platform") or "other"), "ad")),
            date=str(data.get("date") or ""),
            counters=counters,
            row_hash=str(data.get("rowHash") or ""),
            import_batch_id=data.get("importBatchId"),
            source=str(data.get("source") or "manual"),
            created_by=str(data.get("createdBy") or ""),
            created_at=created or "",
            schema_version=int(data.get("schemaVersion") or 1),
        )

    def to_record(self) -> dict[str, Any]:
        return {
            "agencyId": self.agency_id,
            "clientId": self.client_id,
            "platform": self.platform,
            "category": self.category,
            "date": self.date,
            "counters": {k: self.counters.get(k, 0.0) for k in METRIC_COUNTERS},
            "rowHash": self.row_hash,
            "importBatchId": self.import_batch_id,
            "source": self.source,
            "createdBy": self.created_by,
            "createdAt": self.created_at or datetime.now(UTC).isoformat(),
            "schemaVersion": self.schema_version,
        }


def validate_date(value: str) -> str:
    """Accept only YYYY-MM-DD calendar dates."""
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid date {value!r} — expected YYYY-MM-DD") from exc
    if parsed.strftime("%Y-%m-%d") != value:
        raise ValueError(f"invalid date {value!r} — expected YYYY-MM-DD")
    return value


def sanitize_text(value: str) -> str:
    """Formula-injection guard for CSV *import*.

    Spreadsheets execute cells starting with = + - @ (and tab/CR) as formulas.
    Prefixing with a single quote neutralises them while keeping the text.
    """
    if not value:
        return value
    if value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value

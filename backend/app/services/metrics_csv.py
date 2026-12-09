"""CSV import for metrics — mapping, validation, preview, injection guard.

Flow (brief §17.2): upload → parse (2 MB / 1 000 row caps) → map columns →
validate every row → preview (dry-run) → commit as ONE batch with row-hash
duplicate protection → undo deletes the batch. Every text cell is sanitised
against spreadsheet formula injection on the way in; export sanitises too.
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from typing import Any

from app.models.metric import (
    METRIC_CATEGORIES,
    METRIC_COUNTERS,
    METRIC_PLATFORMS,
    PLATFORM_CATEGORY,
    sanitize_text,
    validate_date,
)

MAX_IMPORT_BYTES = 2_000_000  # brief: max 2 MB per CSV
MAX_IMPORT_ROWS = 1_000  # brief: max 1 000 data rows

# Header aliases → canonical field. Lower-cased, non-alphanumerics stripped.
HEADER_ALIASES: dict[str, str | None] = {
    "date": "date",
    "day": "date",
    "platform": "platform",
    "source": "platform",
    "client": "clientId",
    "clientid": "clientId",
    "category": "category",
    "type": "category",
    "impressions": "impressions",
    "impression": "impressions",
    "clicks": "clicks",
    "click": "clicks",
    "ctr": None,  # derived — rejected with guidance, never stored
    "spend": "spend",
    "cost": "spend",
    "amount": "spend",
    "revenue": "revenue",
    "conversions": "conversions",
    "conv": "conversions",
    "leads": "leads",
    "sessions": "sessions",
    "users": "sessions",
}

REQUIRED_FIELDS = ("date", "platform", "clientId")
COUNTER_FIELDS = METRIC_COUNTERS


def _norm_header(raw: str) -> str:
    return "".join(ch for ch in raw.strip().lower() if ch.isalnum())


class CsvImportError(ValueError):
    """User-facing validation failure (422)."""


@dataclass
class MappedRow:
    date: str
    platform: str
    client_id: str
    category: str
    counters: dict[str, float]
    line: int  # 1-based CSV data line (header is line 1)


@dataclass
class CsvPreview:
    headers: list[str]
    mapping: dict[str, str]  # canonical field → original header ("" = absent)
    rows: list[MappedRow] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors and bool(self.rows)

    def summary(self) -> dict[str, Any]:
        return {
            "headers": self.headers,
            "mapping": self.mapping,
            "rowCount": len(self.rows),
            "errorCount": len(self.errors),
            "errors": self.errors[:50],
            "warnings": self.warnings[:50],
            "sample": [
                {
                    "line": row.line,
                    "date": row.date,
                    "platform": row.platform,
                    "clientId": row.client_id,
                    "category": row.category,
                    **{k: row.counters.get(k, 0) for k in COUNTER_FIELDS},
                }
                for row in self.rows[:5]
            ],
            "maxRows": MAX_IMPORT_ROWS,
            "maxBytes": MAX_IMPORT_BYTES,
        }


def parse_and_map(
    content: bytes,
    *,
    mapping: dict[str, str] | None = None,
    default_client_id: str | None = None,
) -> CsvPreview:
    """Parse CSV bytes → mapped, validated rows.

    `mapping` lets the caller override auto-detection: canonical field →
    header name present in the file ("" means “column not present”).
    """
    if len(content) > MAX_IMPORT_BYTES:
        raise CsvImportError(
            f"File is {len(content):,} bytes — limit is {MAX_IMPORT_BYTES:,} bytes."
        )
    try:
        text = content.decode("utf-8-sig")  # strip BOM (Excel exports one)
    except UnicodeDecodeError as exc:
        raise CsvImportError("File must be UTF-8 encoded CSV.") from exc

    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        raise CsvImportError("File is empty — expected a header row.") from None

    headers = [h.strip() for h in header]
    norm = [_norm_header(h) for h in headers]

    # ---- column mapping (auto-detect, then caller overrides) ------------
    detected: dict[str, int] = {}
    for idx, key in enumerate(norm):
        if key in HEADER_ALIASES:
            field_name = HEADER_ALIASES[key]
            if field_name and field_name not in detected:
                detected[field_name] = idx
        elif key == "ctr":
            pass  # see rejection below
    if mapping:
        detected = {}
        for field_name, header_name in mapping.items():
            if not header_name:
                continue
            key = _norm_header(header_name)
            if key not in norm:
                raise CsvImportError(
                    f"Mapping refers to column {header_name!r} which is not in the file."
                )
            detected[field_name] = norm.index(key)

    ctr_cols = [headers[i] for i, k in enumerate(norm) if k == "ctr"]
    missing = [f for f in REQUIRED_FIELDS if f not in detected]
    if "clientId" in missing and default_client_id:
        detected["clientId"] = -1  # sentinel: filled from default_client_id
        missing.remove("clientId")
    if missing:
        raise CsvImportError(
            "Missing required column(s): "
            + ", ".join(missing)
            + ". Add them or map them before importing."
        )

    preview = CsvPreview(
        headers=headers,
        mapping={
            f: (headers[detected[f]] if detected.get(f, -1) >= 0 else "(selected client)")
            for f in (*REQUIRED_FIELDS, *COUNTER_FIELDS)
            if f in detected or (f == "clientId" and detected.get("clientId") == -1)
        },
    )
    if ctr_cols:
        preview.warnings.append(
            f"Ignored derived column {ctr_cols[0]!r} — CTR is calculated server-side."
        )

    # ---- row walk -------------------------------------------------------
    for offset, raw in enumerate(reader, start=2):  # line 1 = header
        if not any(cell.strip() for cell in raw):
            continue  # blank line
        if len(preview.rows) >= MAX_IMPORT_ROWS:
            preview.errors.append(
                f"Too many rows — limit is {MAX_IMPORT_ROWS:,} data rows."
            )
            break
        try:
            row = _map_row(raw, detected, default_client_id, offset, headers)
        except CsvImportError as exc:
            preview.errors.append(f"Line {offset}: {exc}")
            continue
        preview.rows.append(row)

    if not preview.rows and not preview.errors:
        preview.errors.append("No data rows found.")
    return preview


def _map_row(
    raw: list[str],
    detected: dict[str, int],
    default_client_id: str | None,
    line: int,
    headers: list[str],
) -> MappedRow:
    def cell(field_name: str) -> str:
        idx = detected.get(field_name, -2)
        if idx == -1:
            return default_client_id or ""
        if idx == -2 or idx >= len(raw):
            return ""
        return raw[idx].strip()

    date_raw = cell("date")
    try:
        date = validate_date(date_raw)
    except ValueError as exc:
        raise CsvImportError(str(exc)) from None

    platform = sanitize_text(cell("platform")).lower().replace(" ", "_")
    if platform not in METRIC_PLATFORMS:
        raise CsvImportError(
            f"Unknown platform {cell('platform')!r} — one of: "
            + ", ".join(METRIC_PLATFORMS)
        )

    client_id = sanitize_text(cell("clientId"))
    if not client_id:
        raise CsvImportError("clientId is empty.")

    category_raw = sanitize_text(cell("category")).lower()
    if category_raw:
        if category_raw not in METRIC_CATEGORIES:
            raise CsvImportError(
                f"Unknown category {category_raw!r} — one of: "
                + ", ".join(METRIC_CATEGORIES)
            )
        category = category_raw
    else:
        category = PLATFORM_CATEGORY[platform]

    counters: dict[str, float] = {}
    for key in COUNTER_FIELDS:
        raw_val = cell(key)
        if raw_val == "":
            counters[key] = 0.0
            continue
        try:
            value = float(raw_val.replace(",", "").replace("$", "").replace("₹", ""))
        except ValueError:
            raise CsvImportError(
                f"{key} must be a number, got {raw_val!r}."
            ) from None
        if value < 0:
            raise CsvImportError(f"{key} must be >= 0, got {value}.")
        counters[key] = value

    return MappedRow(
        date=date,
        platform=platform,
        client_id=client_id,
        category=category,
        counters=counters,
        line=line,
    )


RATIO_FIELDS = ("ctr", "cpc", "cpm", "cpl", "roas")


def export_csv(
    rows: list[dict[str, Any]], *, exclude_fields: frozenset[str] = frozenset()
) -> str:
    """CSV export with formula-injection protection (brief §17.2).

    Every cell that a spreadsheet would evaluate as a formula (=, +, -, @, tab,
    CR) is prefixed with a single quote BEFORE the value is written out.
    `exclude_fields` drops columns entirely — used to keep spend-derived data
    out of exports for employees without `adSpend:read`.
    """
    counter_fields = [k for k in COUNTER_FIELDS if k not in exclude_fields]
    ratio_fields = [k for k in RATIO_FIELDS if k not in exclude_fields]
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(
        ["date", "platform", "category", "clientId", *counter_fields, *ratio_fields]
    )
    for row in rows:
        counters = row.get("counters") or {}
        ratios = row.get("ratios") or {}

        def fmt(value: Any) -> str:
            if value is None:
                return ""
            text = str(value)
            return sanitize_text(text)

        writer.writerow(
            [
                fmt(row.get("date")),
                fmt(row.get("platform")),
                fmt(row.get("category")),
                fmt(row.get("clientId")),
                *[fmt(counters.get(k, 0)) for k in counter_fields],
                *[fmt(ratios.get(k)) for k in ratio_fields],
            ]
        )
    return out.getvalue()

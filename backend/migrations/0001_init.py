"""0001_init — baseline Firestore documents for a new environment.

Idempotent: only writes documents/fields that are missing. Never edits existing
values. Safe to re-run. `--dry-run` prints what would change without writing.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

MIGRATION_ID = "0001_init"
SCHEMA_VERSION = 1


def plan(db: Any) -> list[tuple[str, dict[str, Any]]]:
    """Return (doc_ref_path, merge_payload) pairs that are missing/outdated."""
    writes: list[tuple[str, dict[str, Any]]] = []

    settings_ref = db.collection("platformSettings").document("global")
    if not settings_ref.get().exists:
        writes.append(
            (
                "platformSettings/global",
                {
                    "id": "global",
                    "manualAgencyApproval": False,
                    "signupsEnabled": True,
                    "maintenanceBannerEnabled": False,
                    "maintenanceBannerMessage": "",
                    "usageWarningThresholdPct": 80,
                    "defaultServices": [],
                    "createdAt": datetime.now(UTC),
                    "updatedAt": datetime.now(UTC),
                    "createdBy": "migration:0001_init",
                    "schemaVersion": SCHEMA_VERSION,
                },
            )
        )
    return writes


def run(db: Any, *, dry_run: bool = False) -> list[str]:
    """Apply the migration. Returns the list of applied doc paths."""
    applied: list[str] = []
    for path, payload in plan(db):
        if dry_run:
            applied.append(f"(dry-run) {path}")
            continue
        collection, _, doc_id = path.partition("/")
        db.collection(collection).document(doc_id).set(payload, merge=True)
        applied.append(path)
    return applied

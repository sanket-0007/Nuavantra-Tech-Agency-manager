"""Restore an agency export (POST /export/agency JSON) into Firestore.

DRY-RUN IS THE DEFAULT: without --apply the script only READS the database
to report what a restore would do, and writes nothing.

Usage:
    python scripts/restore_agency.py export.json                 # dry run
    python scripts/restore_agency.py export.json --apply --yes   # write
    python scripts/restore_agency.py export.json --target-agency ag-new-id

Rules:
  - Existing documents are NEVER overwritten (restore is additive);
    re-running is idempotent.
  - --apply requires --yes (explicit confirmation) in addition.
  - Restored timestamps are ISO-8601 strings exactly as exported.
  - Known limitation: task comment subcollections are not part of the
    export (see docs/BACKUP_RESTORE.md).

Part of the Phase-4 backup/restore drill (§17.5). NEVER point --apply at
production without approval.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.firebase import get_firestore_client  # noqa: E402

# export key → (kind, firestore subcollection) under agencies/{aid}/
SUB_COLLECTIONS: dict[str, str] = {
    "clients": "clients",
    "services": "services",
    "tasks": "tasks",
    "taskTemplates": "taskTemplates",
    "metrics": "metrics",
    "dailyReports": "dailyReports",
    "timeEntries": "timeEntries",
    "invoices": "invoices",
}


def extract_data(payload: dict[str, Any]) -> dict[str, Any]:
    """Accept the API envelope {data: …} or the raw export dict."""
    data = payload.get("data") if isinstance(payload.get("data"), dict) else payload
    if not isinstance(data, dict) or "agency" not in data:
        raise ValueError("not an agency export: missing 'agency'")
    return data


def doc_id_for(key: str, doc: dict[str, Any], agency_id: str) -> str:
    if key == "agency":
        return str(doc.get("id") or agency_id)
    if key == "employees":
        return str(doc.get("id") or doc.get("uid") or "")
    if key == "monthlyReportPlans":
        return f"{doc.get('clientId', '')}_{doc.get('month', '')}"
    return str(doc.get("id") or "")


def build_plan(
    data: dict[str, Any], *, target_agency: str | None
) -> list[tuple[str, dict[str, Any]]]:
    """Return (document_path, document) pairs for everything restorable."""
    agency_id = target_agency or str(data["agency"].get("id") or "")
    if not agency_id:
        raise ValueError("agency id missing — pass --target-agency")

    plan: list[tuple[str, dict[str, Any]]] = []
    agency_doc = dict(data["agency"])
    agency_doc["id"] = agency_id
    if target_agency:
        agency_doc.pop("ownerId", None)  # never reassign ownership implicitly
    plan.append((f"agencies/{agency_id}", agency_doc))

    employees = data.get("employees") or []
    for emp in employees:
        uid = doc_id_for("employees", emp, agency_id)
        if uid:
            plan.append((f"users/{uid}", dict(emp)))

    for key, sub in SUB_COLLECTIONS.items():
        for doc in data.get(key) or []:
            doc_id = doc_id_for(key, doc, agency_id)
            if not doc_id:
                continue
            row = dict(doc)
            row["agencyId"] = agency_id
            plan.append((f"agencies/{agency_id}/{sub}/{doc_id}", row))

    for doc in data.get("monthlyReportPlans") or []:
        doc_id = doc_id_for("monthlyReportPlans", doc, agency_id)
        if doc_id.endswith("_"):
            continue
        row = dict(doc)
        row["agencyId"] = agency_id
        plan.append((f"agencies/{agency_id}/monthlyReports/{doc_id}", row))

    return plan


def _ref(db: Any, path: str):
    parts = path.split("/")
    if len(parts) % 2 != 0:
        raise ValueError(f"bad document path: {path}")
    col = db.collection(parts[0])
    for i in range(1, len(parts), 2):
        col = col.document(parts[i])
        if i + 1 < len(parts):
            col = col.collection(parts[i + 1])
    return col


def restore(
    data: dict[str, Any],
    *,
    db: Any,
    apply: bool = False,
    target_agency: str | None = None,
) -> dict[str, Any]:
    """Dry-run (default) or apply a restore. Returns a stats report.

    Dry-run performs READS only; `apply=True` is the only path that writes,
    and it never overwrites an existing document.
    """
    plan = build_plan(data, target_agency=target_agency)
    stats: dict[str, dict[str, int]] = {}
    created = skipped = 0

    for path, doc in plan:
        collection_key = path.split("/")[2] if path.startswith("agencies/") and len(path.split("/")) > 2 else path.split("/")[0]
        bucket = stats.setdefault(collection_key, {"create": 0, "skip": 0})
        ref = _ref(db, path)
        exists = bool(ref.get().exists)
        if exists:
            bucket["skip"] += 1
            skipped += 1
            continue
        bucket["create"] += 1
        created += 1
        if apply:
            ref.set(doc)

    return {
        "mode": "apply" if apply else "dry-run",
        "targetAgency": (target_agency or data["agency"].get("id")),
        "total": len(plan),
        "wouldCreate" if not apply else "created": created,
        "wouldSkipExisting" if not apply else "skippedExisting": skipped,
        "collections": stats,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Restore an agency export (dry-run by default)")
    parser.add_argument("export", type=Path, help="export JSON file")
    parser.add_argument(
        "--apply",
        action="store_true",
        help="actually write (default is a read-only dry run)",
    )
    parser.add_argument(
        "--yes",
        action="store_true",
        help="required together with --apply: confirm the write",
    )
    parser.add_argument(
        "--target-agency",
        default=None,
        help="restore into a different agency id (additive, ownership field dropped)",
    )
    args = parser.parse_args(argv)

    payload = json.loads(args.export.read_text(encoding="utf-8"))
    data = extract_data(payload)

    if args.apply and not args.yes:
        print("REFUSED: --apply requires --yes (dry run made no writes).", file=sys.stderr)
        return 2
    if args.yes and not args.apply:
        print("note: --yes without --apply is ignored (still a dry run).")

    settings = get_settings()
    if args.apply and settings.is_production:
        print(
            "REFUSED: --apply against a production project is not supported "
            "(restore into a staging project first).",
            file=sys.stderr,
        )
        return 3

    db = get_firestore_client()
    report = restore(
        data, db=db, apply=args.apply, target_agency=args.target_agency
    )
    print(json.dumps(report, indent=2, default=str))
    if not args.apply:
        print("\nDRY RUN — nothing was written. Re-run with --apply --yes to write.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

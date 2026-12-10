"""Migration runner for Firestore (versioned, idempotent, dry-run capable).

Usage:
    python migrations/runner.py --dry-run
    python migrations/runner.py
    python migrations/runner.py --status

State is tracked in the top-level `schema_meta/version` document:
    { "version": 3, "applied": [{"id": "0001_init", "appliedAt": ...}] }

NEVER run migrations against production without explicit approval.
"""

from __future__ import annotations

import argparse
import importlib
import pkgutil
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.firebase import get_firestore_client  # noqa: E402


def discover_migrations() -> list[tuple[int, str, object]]:
    """Return (order, module_name, module) for migrations/0*_*.py, sorted."""
    package_dir = Path(__file__).resolve().parent
    found = []
    for info in pkgutil.iter_modules([str(package_dir)]):
        name = info.name
        if not name[0].isdigit() or name == "runner":
            continue
        module = importlib.import_module(f"migrations.{name}")
        order = int(name.split("_", 1)[0])
        found.append((order, name, module))
    return sorted(found, key=lambda t: t[0])


def applied_ids(db) -> set[str]:
    snap = db.collection("schema_meta").document("version").get()
    if not snap.exists:
        return set()
    data = snap.to_dict() or {}
    return {e.get("id") for e in data.get("applied", [])}


def main() -> int:
    parser = argparse.ArgumentParser(description="Run pending Firestore migrations")
    parser.add_argument("--dry-run", action="store_true", help="Plan only, write nothing")
    parser.add_argument("--status", action="store_true", help="Show applied/pending and exit")
    args = parser.parse_args()

    settings = get_settings()
    if settings.is_production and not args.status and not args.dry_run:
        print(
            "REFUSED: refusing to apply migrations to APP_ENV=production "
            "without explicit approval (run with --dry-run to inspect)."
        )
        return 2

    db = get_firestore_client()
    done = applied_ids(db)
    migrations = discover_migrations()

    if args.status:
        print(f"project: {settings.firebase_project_id}  env: {settings.app_env}")
        for _, name, _ in migrations:
            mark = "applied" if name in done else "PENDING"
            print(f"  [{mark}] {name}")
        return 0

    pending = [(o, n, m) for o, n, m in migrations if n not in done]
    if not pending:
        print("Nothing to apply — schema is up to date.")
        return 0

    applied_now: list[dict] = []
    for _, name, module in pending:
        result = module.run(db, dry_run=args.dry_run)
        print(f"{name}: {result if result else 'no changes'}")
        applied_now.append({"id": name, "appliedAt": datetime.now(UTC)})

    if not args.dry_run and applied_now:
        ref = db.collection("schema_meta").document("version")
        snap = ref.get()
        previous = (snap.to_dict() or {}).get("applied", []) if snap.exists else []
        ref.set(
            {
                "version": max(int(n.split("_", 1)[0]) for _, n, _ in migrations),
                "applied": previous + applied_now,
                "updatedAt": datetime.now(UTC),
            },
            merge=True,
        )
        print("schema_meta/version updated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

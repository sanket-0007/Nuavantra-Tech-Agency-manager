"""Migration unit tests (idempotency + dry-run) using a fake Firestore client."""

from __future__ import annotations

import sys
from pathlib import Path

# make migrations/ importable from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _load_0001():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "mig_0001", Path(__file__).resolve().parents[1] / "migrations" / "0001_init.py"
    )
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


class _Snap:
    def __init__(self, exists: bool, data: dict | None = None):
        self.exists = exists
        self._data = data or {}

    def to_dict(self):
        return dict(self._data)


class _Doc:
    def __init__(self, store: dict, path: tuple[str, str]):
        self.store = store
        self.path = path

    def get(self):
        return _Snap(self.path in self.store, self.store.get(self.path))

    def set(self, payload: dict, merge: bool = False):
        if merge and self.path in self.store:
            self.store[self.path].update(payload)
        else:
            self.store[self.path] = dict(payload)


class _Col:
    def __init__(self, store: dict, name: str):
        self.store = store
        self.name = name

    def document(self, doc_id: str):
        return _Doc(self.store, (self.name, doc_id))


class FakeDB:
    def __init__(self):
        self.store: dict[tuple[str, str], dict] = {}

    def collection(self, name: str):
        return _Col(self.store, name)


def test_migration_writes_baseline_settings():
    mod = _load_0001()
    db = FakeDB()
    applied = mod.run(db)
    assert applied == ["platformSettings/global"]
    doc = db.store[("platformSettings", "global")]
    assert doc["manualAgencyApproval"] is False
    assert doc["signupsEnabled"] is True
    assert doc["schemaVersion"] == 1


def test_migration_is_idempotent():
    mod = _load_0001()
    db = FakeDB()
    assert mod.run(db)  # first run writes
    assert mod.run(db) == []  # second run is a no-op


def test_migration_dry_run_writes_nothing():
    mod = _load_0001()
    db = FakeDB()
    applied = mod.run(db, dry_run=True)
    assert applied and applied[0].startswith("(dry-run)")
    assert db.store == {}


def test_migration_preserves_manual_settings_on_rerun():
    mod = _load_0001()
    db = FakeDB()
    mod.run(db)
    # operator changed a setting, then re-runs migration
    db.store[("platformSettings", "global")]["manualAgencyApproval"] = True
    mod.run(db)
    assert db.store[("platformSettings", "global")]["manualAgencyApproval"] is True

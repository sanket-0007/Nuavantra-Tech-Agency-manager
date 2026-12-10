"""Restore script (§17.5): dry-run is the default and writes nothing;
apply is additive and idempotent; production writes are refused."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import restore_agency as ra  # noqa: E402


class FakeSnap:
    def __init__(self, exists: bool) -> None:
        self.exists = exists


class FakeDoc:
    def __init__(self, store: dict, path: str) -> None:
        self._store = store
        self._path = path

    def get(self) -> FakeSnap:
        return FakeSnap(self._path in self._store)

    def set(self, doc: dict) -> None:
        self._store[self._path] = doc

    def collection(self, name: str) -> FakeCol:
        return FakeCol(self._store, f"{self._path}/{name}")


class FakeCol:
    def __init__(self, store: dict, prefix: str) -> None:
        self._store = store
        self._prefix = prefix

    def document(self, doc_id: str) -> FakeDoc:
        return FakeDoc(self._store, f"{self._prefix}/{doc_id}")

    def collection(self, name: str) -> FakeCol:
        return FakeCol(self._store, f"{self._prefix}/{name}")


class FakeDb:
    def __init__(self) -> None:
        self.store: dict[str, dict] = {}

    def collection(self, name: str) -> FakeCol:
        return FakeCol(self.store, name)


def _payload() -> dict:
    return {
        "format": "json",
        "data": {
            "agency": {"id": "ag1", "name": "Nuavantra Tech", "status": "active"},
            "employees": [{"id": "u1", "uid": "u1", "email": "a@x.com", "role": "agencyAdmin"}],
            "clients": [{"id": "c1", "agencyId": "ag1", "name": "Acme"}],
            "services": [{"id": "s1", "agencyId": "ag1", "name": "SEO"}],
            "tasks": [{"id": "t1", "agencyId": "ag1", "title": "Ship"}],
            "taskTemplates": [],
            "metrics": [{"id": "m1", "agencyId": "ag1", "impressions": 10}],
            "dailyReports": [{"id": "d1", "agencyId": "ag1", "content": "done"}],
            "timeEntries": [{"id": "te1", "agencyId": "ag1", "hours": 2}],
            "invoices": [{"id": "i1", "agencyId": "ag1", "amount": 100}],
            "monthlyReportPlans": [
                {"agencyId": "ag1", "clientId": "c1", "month": "2026-12", "plan": "Go"}
            ],
        },
    }


def test_extract_data_validation():
    data = ra.extract_data(_payload())
    assert data["agency"]["id"] == "ag1"
    # raw (unwrapped) export also accepted
    raw = ra.extract_data(_payload()["data"])
    assert raw["agency"]["id"] == "ag1"
    try:
        ra.extract_data({"nope": 1})
        raise AssertionError("expected ValueError")
    except ValueError:
        pass


def test_dry_run_writes_nothing():
    db = FakeDb()
    report = ra.restore(ra.extract_data(_payload()), db=db, apply=False)

    assert report["mode"] == "dry-run"
    # agency + employee + 7 subcollection docs + 1 plan = 10
    assert report["wouldCreate"] == report["total"] == 10
    assert report["wouldSkipExisting"] == 0
    assert db.store == {}  # ← the critical guarantee: zero writes


def test_apply_writes_and_is_idempotent():
    db = FakeDb()
    data = ra.extract_data(_payload())

    report = ra.restore(data, db=db, apply=True)
    assert report["mode"] == "apply"
    assert report["created"] == 10
    assert report["skippedExisting"] == 0
    assert "agencies/ag1" in db.store
    assert "agencies/ag1/clients/c1" in db.store
    assert "users/u1" in db.store
    assert "agencies/ag1/monthlyReports/c1_2026-12" in db.store
    # agencyId rewritten consistently on subcollection docs
    assert db.store["agencies/ag1/tasks/t1"]["agencyId"] == "ag1"

    # second run: everything exists → skipped, nothing overwritten
    report2 = ra.restore(data, db=db, apply=True)
    assert report2["created"] == 0
    assert report2["skippedExisting"] == 10

    # an existing doc is never clobbered
    db.store["agencies/ag1/clients/c1"]["name"] = "Edited elsewhere"
    ra.restore(data, db=db, apply=True)
    assert db.store["agencies/ag1/clients/c1"]["name"] == "Edited elsewhere"


def test_target_agency_rewrites_paths_and_drops_owner():
    payload = _payload()
    payload["data"]["agency"]["ownerId"] = "original-owner"
    db = FakeDb()
    report = ra.restore(
        ra.extract_data(payload), db=db, apply=True, target_agency="ag-new"
    )
    assert report["targetAgency"] == "ag-new"
    assert "agencies/ag-new" in db.store
    assert "agencies/ag-new/clients/c1" in db.store
    assert "ownerId" not in db.store["agencies/ag-new"]
    assert db.store["agencies/ag-new/clients/c1"]["agencyId"] == "ag-new"
    # original agency untouched
    assert "agencies/ag1" not in db.store


def test_main_refuses_apply_without_yes(tmp_path, monkeypatch):
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_payload()), encoding="utf-8")
    monkeypatch.setattr(ra, "get_firestore_client", FakeDb)

    # --apply without --yes → exit 2, before any DB connection
    assert ra.main([str(export), "--apply"]) == 2
    # plain dry run → exit 0 (reads only)
    assert ra.main([str(export)]) == 0
    # --yes without --apply stays a dry run (exit 0)
    assert ra.main([str(export), "--yes"]) == 0


def test_main_refuses_production_apply(tmp_path, monkeypatch):
    export = tmp_path / "export.json"
    export.write_text(json.dumps(_payload()), encoding="utf-8")
    monkeypatch.setattr(
        ra, "get_settings", lambda: SimpleNamespace(is_production=True)
    )
    monkeypatch.setattr(ra, "get_firestore_client", lambda: (_ for _ in ()).throw(AssertionError("must not connect")))
    assert ra.main([str(export), "--apply", "--yes"]) == 3

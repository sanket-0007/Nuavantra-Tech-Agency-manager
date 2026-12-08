"""Clients & Services API — RBAC, validation, CRUD flows (in-memory fakes)."""

from __future__ import annotations

import uuid


def _admin_env(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee_env(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)
    return token, aid


# ------------------------------------------------------------------ clients


class TestClientsApi:
    def test_admin_create_list_get_patch_delete_restore(self, env):
        token, aid = _admin_env(env)
        h = env.headers(token)

        created = env.client.post(
            "/api/v1/clients",
            json={"name": "Acme Co", "status": "active", "notes": "VIP"},
            headers=h,
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["name"] == "Acme Co"
        assert body["status"] == "active"
        assert body["isDeleted"] is False
        cid = body["id"]

        listed = env.client.get("/api/v1/clients", headers=h)
        assert listed.status_code == 200
        assert [c["id"] for c in listed.json()["items"]] == [cid]

        got = env.client.get(f"/api/v1/clients/{cid}", headers=h)
        assert got.status_code == 200
        assert got.json()["notes"] == "VIP"

        patched = env.client.patch(
            f"/api/v1/clients/{cid}", json={"status": "on_hold", "name": "Acme Corp"}, headers=h
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "on_hold"
        assert patched.json()["name"] == "Acme Corp"

        deleted = env.client.delete(f"/api/v1/clients/{cid}", headers=h)
        assert deleted.status_code == 204
        assert env.client.get(f"/api/v1/clients/{cid}", headers=h).status_code == 200  # still fetchable by id
        listed2 = env.client.get("/api/v1/clients", headers=h)
        assert listed2.json()["items"] == []

        restored = env.client.post(f"/api/v1/clients/{cid}/restore", headers=h)
        assert restored.status_code == 200
        assert restored.json()["isDeleted"] is False

    def test_status_filter_and_search(self, env):
        token, _ = _admin_env(env)
        h = env.headers(token)
        for name, status in (("Alpha", "active"), ("Beta", "prospect"), ("Alpine", "active")):
            r = env.client.post("/api/v1/clients", json={"name": name, "status": status}, headers=h)
            assert r.status_code == 201

        actives = env.client.get("/api/v1/clients?status=active", headers=h).json()["items"]
        assert {c["name"] for c in actives} == {"Alpha", "Alpine"}

        found = env.client.get("/api/v1/clients?q=alp", headers=h).json()["items"]
        assert {c["name"] for c in found} == {"Alpha", "Alpine"}

    def test_validation_rejects_bad_urls_and_colours(self, env):
        token, _ = _admin_env(env)
        h = env.headers(token)
        bad_url = env.client.post(
            "/api/v1/clients",
            json={"name": "X", "brandKit": {"logoUrl": "javascript:alert(1)"}},
            headers=h,
        )
        assert bad_url.status_code == 422
        bad_colour = env.client.post(
            "/api/v1/clients",
            json={"name": "X", "brandKit": {"colors": ["not-a-color"]}},
            headers=h,
        )
        assert bad_colour.status_code == 422

    def test_brand_kit_roundtrip(self, env):
        token, _ = _admin_env(env)
        h = env.headers(token)
        r = env.client.post(
            "/api/v1/clients",
            json={
                "name": "Branded",
                "brandKit": {
                    "logoUrl": "https://cdn.example.com/logo.png",
                    "colors": ["#112233", "#abcdef"],
                    "fonts": ["Inter"],
                    "guidelines": "Dark UI only",
                },
            },
            headers=h,
        )
        assert r.status_code == 201, r.text
        kit = r.json()["brandKit"]
        assert kit["colors"] == ["#112233", "#abcdef"]
        assert kit["guidelines"] == "Dark UI only"

    def test_employee_can_read_but_not_write(self, env):
        token, _ = _employee_env(env)
        h = env.headers(token)
        assert env.client.get("/api/v1/clients", headers=h).status_code == 200
        denied = env.client.post("/api/v1/clients", json={"name": "Nope"}, headers=h)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "FORBIDDEN"

    def test_tenant_isolation(self, env):
        token_a, _ = _admin_env(env)
        token_b, _ = _admin_env(env)
        created = env.client.post(
            "/api/v1/clients", json={"name": "Secret"}, headers=env.headers(token_a)
        )
        cid = created.json()["id"]
        # agency B cannot see or touch agency A's client
        assert env.client.get(f"/api/v1/clients/{cid}", headers=env.headers(token_b)).status_code == 404
        assert env.client.delete(f"/api/v1/clients/{cid}", headers=env.headers(token_b)).status_code == 404
        listed = env.client.get("/api/v1/clients", headers=env.headers(token_b)).json()
        assert listed["items"] == []

    def test_patch_without_changes_is_422(self, env):
        token, _ = _admin_env(env)
        created = env.client.post(
            "/api/v1/clients", json={"name": "Empty"}, headers=env.headers(token)
        )
        cid = created.json()["id"]
        r = env.client.patch(f"/api/v1/clients/{cid}", json={}, headers=env.headers(token))
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "NO_CHANGES"

    def test_restore_non_deleted_is_409(self, env):
        token, _ = _admin_env(env)
        created = env.client.post(
            "/api/v1/clients", json={"name": "Alive"}, headers=env.headers(token)
        )
        cid = created.json()["id"]
        r = env.client.post(f"/api/v1/clients/{cid}/restore", headers=env.headers(token))
        assert r.status_code == 409


# ----------------------------------------------------------------- services


class TestServicesApi:
    def test_admin_crud_flow(self, env):
        token, _ = _admin_env(env)
        h = env.headers(token)
        created = env.client.post(
            "/api/v1/services",
            json={"name": "SEO Audit", "description": "Full audit", "defaultRatePerHour": 120},
            headers=h,
        )
        assert created.status_code == 201, created.text
        sid = created.json()["id"]
        assert created.json()["defaultRatePerHour"] == 120

        listed = env.client.get("/api/v1/services", headers=h).json()["items"]
        assert [s["id"] for s in listed] == [sid]

        patched = env.client.patch(
            f"/api/v1/services/{sid}", json={"status": "inactive"}, headers=h
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "inactive"

        assert env.client.delete(f"/api/v1/services/{sid}", headers=h).status_code == 204
        assert env.client.get("/api/v1/services", headers=h).json()["items"] == []

    def test_employee_can_read_catalogue_but_not_manage(self, env):
        token, _ = _employee_env(env)
        h = env.headers(token)
        assert env.client.get("/api/v1/services", headers=h).status_code == 200
        denied = env.client.post("/api/v1/services", json={"name": "Nope"}, headers=h)
        assert denied.status_code == 403

    def test_negative_rate_rejected(self, env):
        token, _ = _admin_env(env)
        r = env.client.post(
            "/api/v1/services",
            json={"name": "Bad", "defaultRatePerHour": -5},
            headers=env.headers(token),
        )
        assert r.status_code == 422

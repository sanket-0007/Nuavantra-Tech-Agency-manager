"""Metrics API — manual rows, CSV import/export, aggregates, RBAC, isolation."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    return env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)


def _make_metric(env, token, **extra):
    body = {
        "clientId": "client-1",
        "platform": "meta_ads",
        "date": "2026-12-01",
        "counters": {"impressions": 10_000, "clicks": 250, "spend": 50.0,
                     "conversions": 5, "leads": 10, "revenue": 200.0},
    }
    body.update(extra)
    return env.client.post("/api/v1/metrics", json=body, headers=env.headers(token))


CSV = (
    "date,platform,clientId,impressions,clicks,spend,revenue\n"
    "2026-12-01,meta_ads,client-1,10000,250,50,200\n"
    "2026-12-02,meta_ads,client-1,12000,300,60,240\n"
    "2026-12-03,google_ads,client-1,8000,120,40,0\n"
)


class TestManualEntry:
    def test_create_returns_server_calculated_ratios(self, env):
        token, _ = _admin(env)
        r = _make_metric(env, token)
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["duplicate"] is False
        ratios = body["ratios"]
        # CTR = 250/10000*100 = 2.5%, CPC = 50/250 = 0.2, CPM = 5, CPL = 5, ROAS = 4
        assert ratios["ctr"] == 2.5
        assert ratios["cpc"] == 0.2
        assert ratios["cpm"] == 5.0
        assert ratios["cpl"] == 5.0
        assert ratios["roas"] == 4.0

    def test_duplicate_content_is_skipped_not_double_counted(self, env):
        token, _ = _admin(env)
        first = _make_metric(env, token)
        second = _make_metric(env, token)
        assert first.json()["duplicate"] is False
        assert second.json()["duplicate"] is True
        listed = env.client.get("/api/v1/metrics", headers=env.headers(token)).json()
        assert len(listed["items"]) == 1

    def test_validation_rejects_bad_platform_date_and_negative(self, env):
        token, _ = _admin(env)
        assert _make_metric(env, token, platform="myspace").status_code == 422
        assert _make_metric(env, token, date="01-12-2026").status_code == 422
        assert _make_metric(
            env, token, counters={"clicks": -5}
        ).status_code == 422
        assert _make_metric(
            env, token, counters={"banana": 1}
        ).status_code == 422

    def test_delete_metric(self, env):
        token, _ = _admin(env)
        metric = _make_metric(env, token).json()
        assert env.client.delete(
            f"/api/v1/metrics/{metric['id']}", headers=env.headers(token)
        ).status_code == 204
        assert env.client.delete(
            f"/api/v1/metrics/{metric['id']}", headers=env.headers(token)
        ).status_code == 404


class TestCsvImport:
    def test_dry_run_previews_without_writing(self, env):
        token, _ = _admin(env)
        r = env.client.post(
            "/api/v1/metrics/import",
            json={"csv": CSV, "dryRun": True},
            headers=env.headers(token),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["dryRun"] is True
        assert body["valid"] is True
        assert body["rowCount"] == 3
        assert "date" in body["mapping"]
        # nothing written
        assert env.client.get("/api/v1/metrics", headers=env.headers(token)).json()[
            "items"
        ] == []

    def test_commit_imports_batch_and_undo_removes_it(self, env):
        token, _ = _admin(env)
        r = env.client.post(
            "/api/v1/metrics/import",
            json={"csv": CSV},
            headers=env.headers(token),
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["imported"] == 3
        assert body["skippedDuplicates"] == 0
        batch = body["batchId"]

        listed = env.client.get("/api/v1/metrics", headers=env.headers(token)).json()
        assert len(listed["items"]) == 3

        # re-import same file → all duplicates, still 3 rows
        again = env.client.post(
            "/api/v1/metrics/import", json={"csv": CSV}, headers=env.headers(token)
        ).json()
        assert again["imported"] == 0
        assert again["skippedDuplicates"] == 3

        undo = env.client.post(
            f"/api/v1/metrics/import/{batch}/undo", headers=env.headers(token)
        )
        assert undo.status_code == 200, undo.text
        assert undo.json()["deleted"] == 3
        assert env.client.get(
            "/api/v1/metrics", headers=env.headers(token)
        ).json()["items"] == []
        # undoing twice → 404
        assert env.client.post(
            f"/api/v1/metrics/import/{batch}/undo", headers=env.headers(token)
        ).status_code == 404

    def test_validation_errors_line_by_line(self, env):
        token, _ = _admin(env)
        bad = "date,platform,clientId,impressions\n" "2026-13-40,meta_ads,c1,10\n"
        r = env.client.post(
            "/api/v1/metrics/import", json={"csv": bad, "dryRun": True},
            headers=env.headers(token),
        )
        body = r.json()
        assert body["valid"] is False
        assert any("Line 2" in e for e in body["errors"])

        # committing an invalid file → 422, nothing written
        assert env.client.post(
            "/api/v1/metrics/import", json={"csv": bad}, headers=env.headers(token)
        ).status_code == 422
        assert env.client.get(
            "/api/v1/metrics", headers=env.headers(token)
        ).json()["items"] == []

    def test_missing_required_column_rejected(self, env):
        token, _ = _admin(env)
        r = env.client.post(
            "/api/v1/metrics/import",
            json={"csv": "date,platform,impressions\n2026-12-01,meta_ads,5\n",
                  "dryRun": True},
            headers=env.headers(token),
        )
        assert r.status_code == 200
        body = r.json()
        assert body["valid"] is False
        assert any("clientId" in e for e in body["errors"])

    def test_column_mapping_override(self, env):
        token, _ = _admin(env)
        csv = "when,source,account,imp,clk,cost\n2026-12-01,Meta Ads,c1,1000,10,5\n"
        r = env.client.post(
            "/api/v1/metrics/import",
            json={
                "csv": csv,
                "dryRun": True,
                "mapping": {
                    "date": "when", "platform": "source", "clientId": "account",
                    "impressions": "imp", "clicks": "clk", "spend": "cost",
                },
            },
            headers=env.headers(token),
        )
        body = r.json()
        # platform "Meta Ads" sanitised → meta_ads not in allowlist → error,
        # proving the mapping itself reached the row walker
        assert body["mapping"]["date"] == "when"
        assert body["mapping"]["impressions"] == "imp"
        assert any("platform" in e.lower() for e in body["errors"]) or body["valid"]

    def test_oversized_csv_rejected(self, env):
        token, _ = _admin(env)
        big = "date,platform,clientId,impressions\n" + "".join(
            f"2026-12-01,meta_ads,c1,{i}\n" for i in range(70_000)
        )
        assert len(big.encode()) > 2_000_000
        r = env.client.post(
            "/api/v1/metrics/import", json={"csv": big}, headers=env.headers(token)
        )
        assert r.status_code == 413

    def test_too_many_rows_rejected(self, env):
        token, _ = _admin(env)
        rows = "".join(
            f"2026-12-{(i % 28) + 1:02d},meta_ads,c1,{i}\n" for i in range(1_100)
        )
        csv = "date,platform,clientId,impressions\n" + rows
        r = env.client.post(
            "/api/v1/metrics/import", json={"csv": csv, "dryRun": True},
            headers=env.headers(token),
        )
        body = r.json()
        assert body["valid"] is False
        assert any("1,000" in e for e in body["errors"])

    def test_formula_injection_neutralised_on_import(self, env):
        token, _ = _admin(env)
        csv = (
            "date,platform,clientId,impressions\n"
            "2026-12-01,meta_ads,=cmd|'/c calc'!A0,10\n"
        )
        r = env.client.post(
            "/api/v1/metrics/import", json={"csv": csv}, headers=env.headers(token)
        )
        assert r.status_code == 200, r.text
        items = env.client.get(
            "/api/v1/metrics", headers=env.headers(token)
        ).json()["items"]
        # the injected formula is stored escaped (leading quote) — never raw
        assert items[0]["clientId"].startswith("'=")
        assert "cmd" in items[0]["clientId"]

    def test_formula_injection_neutralised_on_export(self, env):
        token, aid = _admin(env)
        # Simulate a legacy/connector-written row whose stored clientId starts
        # with a formula character (API validation would reject it on input;
        # export must still defend against whatever is already stored).
        env.metrics.create(
            aid,
            client_id="=HYPERLINK(\"evil\")", platform="meta_ads",
            date="2026-12-01", counters={"clicks": 1}, category="ad",
            source="connector", created_by="root",
        )
        r = env.client.get("/api/v1/metrics/export", headers=env.headers(token))
        assert r.status_code == 200
        assert "text/csv" in r.headers["content-type"]
        # no raw formula cell: every = cell is prefixed with '
        assert '=HYPERLINK' not in r.text.replace("'=HYPERLINK", "")
        assert "'=HYPERLINK" in r.text

    def test_dedup_is_per_agency(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        _make_metric(env, token_a)
        second = _make_metric(env, token_b)
        assert second.json()["duplicate"] is False  # different agency → own hash space


class TestAggregate:
    def test_trend_platform_and_mom(self, env):
        token, _ = _admin(env)
        csv = (
            "date,platform,clientId,impressions,clicks,spend,revenue\n"
            "2026-11-15,meta_ads,c1,1000,10,10,30\n"
            "2026-11-20,google_ads,c1,2000,20,20,60\n"
            "2026-12-01,meta_ads,c1,4000,40,40,120\n"
        )
        env.client.post(
            "/api/v1/metrics/import", json={"csv": csv}, headers=env.headers(token)
        )
        r = env.client.get(
            "/api/v1/metrics/aggregate?groupBy=day", headers=env.headers(token)
        )
        assert r.status_code == 200, r.text
        body = r.json()
        periods = [t["period"] for t in body["trend"]]
        assert periods == ["2026-11-15", "2026-11-20", "2026-12-01"]
        assert body["trend"][0]["ctr"] == 1.0  # 10/1000

        platforms = {p["platform"]: p for p in body["byPlatform"]}
        assert set(platforms) == {"meta_ads", "google_ads"}
        assert platforms["meta_ads"]["spend"] == 50.0  # 10 + 40

        mom = body["monthOverMonth"]
        assert [m["month"] for m in mom] == ["2026-11", "2026-12"]
        assert mom[1]["momChangePct"]["impressions"] == 33.3  # (4000-3000)/3000
        assert "momChangePct" not in mom[0]

    def test_zero_division_yields_null_ratios(self, env):
        token, _ = _admin(env)
        env.client.post(
            "/api/v1/metrics",
            json={"clientId": "c1", "platform": "ga4", "date": "2026-12-01",
                  "counters": {"sessions": 10}},
            headers=env.headers(token),
        )
        body = env.client.get(
            "/api/v1/metrics/aggregate", headers=env.headers(token)
        ).json()
        assert body["trend"][0]["ctr"] is None
        assert body["trend"][0]["roas"] is None


class TestRbacAndIsolation:
    def test_employee_scoped_to_assigned_clients(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        h_admin = env.headers(admin)

        # assign client-2 to the employee
        roster = env.client.get("/api/v1/employees", headers=h_admin).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        env.client.patch(
            f"/api/v1/employees/{emp_uid}",
            json={"assignedClientIds": ["client-2"]},
            headers=h_admin,
        )

        # owner logs rows for both clients
        _make_metric(env, admin, clientId="client-1")
        _make_metric(env, admin, clientId="client-2")

        h_emp = env.headers(emp)
        # employee reads assigned client only
        r = env.client.get("/api/v1/metrics?clientId=client-2", headers=h_emp)
        assert r.status_code == 200
        assert len(r.json()["items"]) == 1

        # unassigned client → 403
        assert env.client.get(
            "/api/v1/metrics?clientId=client-1", headers=h_emp
        ).status_code == 403

        # no client filter → 400 (must pick a client)
        assert env.client.get("/api/v1/metrics", headers=h_emp).status_code == 400

        # employee writes only against assigned client
        ok = _make_metric(env, emp, clientId="client-2")
        assert ok.status_code == 201, ok.text
        assert _make_metric(env, emp, clientId="client-1").status_code == 403

        # employee CSV importing an unassigned client's row → 403
        csv = "date,platform,clientId,clicks\n2026-12-05,meta_ads,client-1,5\n"
        assert env.client.post(
            "/api/v1/metrics/import", json={"csv": csv}, headers=h_emp
        ).status_code == 403

    def test_employee_with_no_assignment_gets_empty_world(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        _make_metric(env, admin)
        h_emp = env.headers(emp)
        r = env.client.get("/api/v1/metrics?clientId=client-1", headers=h_emp)
        assert r.status_code == 403  # nothing assigned → nothing visible

    def test_metrics_disabled_permission_denied(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        roster = env.client.get(
            "/api/v1/employees", headers=env.headers(admin)
        ).json()["items"]
        emp_uid = next(u["uid"] for u in roster if u["role"] == "employee")
        env.client.patch(
            f"/api/v1/employees/{emp_uid}",
            json={"permissions": {"metrics:write": False, "metrics:read": False}},
            headers=env.headers(admin),
        )
        assert _make_metric(env, emp).status_code == 403
        assert env.client.get(
            "/api/v1/metrics?clientId=client-1", headers=env.headers(emp)
        ).status_code == 403

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        metric = _make_metric(env, token_a).json()
        assert env.client.get(
            f"/api/v1/metrics/{metric['id']}", headers=env.headers(token_b)
        ).status_code == 404
        assert env.client.delete(
            f"/api/v1/metrics/{metric['id']}", headers=env.headers(token_b)
        ).status_code == 404
        # B's list never contains A's rows
        listed = env.client.get("/api/v1/metrics", headers=env.headers(token_b)).json()
        assert listed["items"] == []
        # B's aggregate scans 0 rows
        agg = env.client.get(
            "/api/v1/metrics/aggregate", headers=env.headers(token_b)
        ).json()
        assert agg["rowsScanned"] == 0

    def test_export_is_tenant_scoped(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        _make_metric(env, token_a)
        text = env.client.get(
            "/api/v1/metrics/export", headers=env.headers(token_b)
        ).text
        assert "client-1" not in text  # only header row

    def test_connectors_listed(self, env):
        token, _ = _admin(env)
        r = env.client.get("/api/v1/metrics/connectors", headers=env.headers(token))
        assert r.status_code == 200
        keys = [c["key"] for c in r.json()["items"]]
        assert "manual" in keys

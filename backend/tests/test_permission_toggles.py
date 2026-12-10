"""Per-employee toggles + the 24h own-entry editing window (brief §17.2).

- canCreateClients  → `clients:write` (opt-in, default off for employees)
- canViewAdSpend    → `adSpend:read`  (opt-in; spend is redacted without it)
- canViewFinance    → `finance:read`  (opt-in, default off for employees)
- editing window    → employees edit own entries for 24h after creation
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(
        f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid
    )
    return token, aid


def _employee(env, aid, *, assigned=None):
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid)
    if assigned:
        env.users.store[uid]["assignedClientIds"] = list(assigned)
    return token, uid


def _grant(env, owner_token, uid, permissions: dict[str, bool]):
    res = env.client.patch(
        f"/api/v1/employees/{uid}",
        json={"permissions": permissions},
        headers=env.headers(owner_token),
    )
    assert res.status_code == 200, res.text
    return res


class TestAdSpendToggle:
    def _setup(self, env):
        admin, aid = _admin(env)
        emp, uid = _employee(env, aid, assigned=["client-1"])
        res = env.client.post(
            "/api/v1/metrics",
            json={
                "clientId": "client-1",
                "platform": "meta_ads",
                "date": "2026-12-01",
                "counters": {"impressions": 1000, "clicks": 40, "spend": 25.5,
                             "conversions": 3, "leads": 6, "revenue": 120.0},
            },
            headers=env.headers(admin),
        )
        assert res.status_code == 201, res.text
        return admin, aid, emp, uid

    def test_spend_redacted_without_ad_spend_read(self, env):
        admin, _aid, emp, _uid = self._setup(env)
        h = env.headers(emp)

        listed = env.client.get(
            "/api/v1/metrics?clientId=client-1", headers=h
        )
        assert listed.status_code == 200, listed.text
        items = listed.json()["items"]
        assert items, "employee sees their assigned client's rows"
        assert "spend" not in items[0]["counters"]
        assert items[0]["counters"]["clicks"] == 40  # other counters intact
        for derived in ("cpc", "cpm", "cpl", "roas"):
            assert derived not in items[0]["ratios"], "spend-derived ratios hidden"
        assert "ctr" in items[0]["ratios"], "ctr is spend-free and stays"

        agg = env.client.get(
            "/api/v1/metrics/aggregate?clientId=client-1", headers=h
        )
        assert agg.status_code == 200, agg.text
        assert "spend" not in agg.text

        csv_res = env.client.get(
            "/api/v1/metrics/export?clientId=client-1", headers=h
        )
        assert csv_res.status_code == 200
        header = csv_res.text.strip().split("\n")[0].split(",")
        assert "spend" not in header, "spend column excluded for employees"
        assert "cpc" not in header and "roas" not in header
        assert "25.5" not in csv_res.text, "no spend value anywhere in export"
        assert "1000" in csv_res.text, "other counters still exported"

        # owner still sees everything
        admin_csv = env.client.get(
            "/api/v1/metrics/export?clientId=client-1", headers=env.headers(admin)
        )
        assert "25.5" in admin_csv.text
        assert "spend" in admin_csv.text.split("\n")[0].split(",")

    def test_owner_grant_restores_spend(self, env):
        admin, _aid, emp, uid = self._setup(env)
        _grant(env, admin, uid, {"adSpend:read": True})

        listed = env.client.get(
            "/api/v1/metrics?clientId=client-1", headers=env.headers(emp)
        )
        assert listed.status_code == 200
        counters = listed.json()["items"][0]["counters"]
        assert counters["spend"] == 25.5

    def test_admin_unaffected_by_default(self, env):
        admin, _aid, _emp, _uid = self._setup(env)
        listed = env.client.get("/api/v1/metrics?clientId=client-1", headers=env.headers(admin))
        assert listed.json()["items"][0]["counters"]["spend"] == 25.5


class TestCreateClientsToggle:
    def test_employee_denied_then_granted(self, env):
        admin, aid = _admin(env)
        emp, uid = _employee(env, aid)
        h = env.headers(emp)

        denied = env.client.post(
            "/api/v1/clients", json={"name": "Sneaky"}, headers=h
        )
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "FORBIDDEN"

        _grant(env, admin, uid, {"clients:write": True})
        allowed = env.client.post(
            "/api/v1/clients", json={"name": "Now Allowed"}, headers=h
        )
        assert allowed.status_code == 201, allowed.text

        # revoke again → denied
        _grant(env, admin, uid, {"clients:write": False})
        denied_again = env.client.post(
            "/api/v1/clients", json={"name": "Nope"}, headers=h
        )
        assert denied_again.status_code == 403


class TestFinanceToggle:
    def test_employee_denied_then_granted(self, env):
        admin, aid = _admin(env)
        emp, uid = _employee(env, aid)
        h = env.headers(emp)

        denied = env.client.get("/api/v1/finance/invoices", headers=h)
        assert denied.status_code == 403
        assert denied.json()["error"]["code"] == "FORBIDDEN"

        _grant(env, admin, uid, {"finance:read": True})
        allowed = env.client.get("/api/v1/finance/invoices", headers=h)
        assert allowed.status_code == 200, allowed.text


class TestOwnEntryEditWindow:
    def test_time_entry_window_for_employee_and_admin_exempt(self, env):
        admin, aid = _admin(env)
        emp, _uid = _employee(env, aid)
        h = env.headers(emp)

        created = env.client.post(
            "/api/v1/time-entries",
            json={"date": "2026-12-08", "hours": 2},
            headers=h,
        )
        assert created.status_code == 201, created.text
        entry_id = created.json()["id"]

        # inside the window → allowed
        ok = env.client.patch(
            f"/api/v1/time-entries/{entry_id}",
            json={"note": "corrected"},
            headers=h,
        )
        assert ok.status_code == 200, ok.text

        # backdate past 24h → employee edit denied
        env.time_entries.store[aid][entry_id]["createdAt"] = (
            datetime.now(UTC) - timedelta(hours=25)
        )
        late = env.client.patch(
            f"/api/v1/time-entries/{entry_id}",
            json={"note": "too late"},
            headers=h,
        )
        assert late.status_code == 409
        assert late.json()["error"]["code"] == "EDIT_WINDOW_CLOSED"

        late_delete = env.client.delete(
            f"/api/v1/time-entries/{entry_id}", headers=h
        )
        assert late_delete.status_code == 409

        # owner (admin) can still correct the frozen entry
        admin_fix = env.client.patch(
            f"/api/v1/time-entries/{entry_id}",
            json={"note": "owner correction"},
            headers=env.headers(admin),
        )
        assert admin_fix.status_code == 200, admin_fix.text

    def test_daily_report_window(self, env):
        admin, aid = _admin(env)
        emp, _uid = _employee(env, aid)

        created = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Day one."},
            headers=env.headers(emp),
        )
        assert created.status_code == 201, created.text
        report_id = created.json()["id"]

        env.reports.store[aid][report_id]["createdAt"] = (
            datetime.now(UTC) - timedelta(hours=30)
        )
        late = env.client.patch(
            f"/api/v1/daily-reports/{report_id}",
            json={"content": "Rewrote history."},
            headers=env.headers(emp),
        )
        assert late.status_code == 409
        assert late.json()["error"]["code"] == "EDIT_WINDOW_CLOSED"

        # the owner editing their OWN report is exempt (admin role)
        own = env.client.post(
            "/api/v1/daily-reports",
            json={"date": "2026-12-08", "content": "Owner day."},
            headers=env.headers(admin),
        )
        assert own.status_code == 201, own.text
        own_id = own.json()["id"]
        env.reports.store[aid][own_id]["createdAt"] = (
            datetime.now(UTC) - timedelta(hours=30)
        )
        admin_edit = env.client.patch(
            f"/api/v1/daily-reports/{own_id}",
            json={"content": "Owner day, corrected."},
            headers=env.headers(admin),
        )
        assert admin_edit.status_code == 200, admin_edit.text

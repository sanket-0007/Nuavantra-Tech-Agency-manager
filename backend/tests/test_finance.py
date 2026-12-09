"""Finance tracker — invoices, reminders, retainers, profitability, permissions.

Unit tests run against in-memory fakes; emulator integration tests cover the
InvoiceRepository itself (tests/integration/test_repositories_emulator.py).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid, **extra):
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid, **extra)
    return token, uid


def _client(env, h, name="Acme Co"):
    r = env.client.post("/api/v1/clients", json={"name": name, "status": "active"}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def _invoice(env, h, client_id, **overrides):
    today = datetime.now(UTC).date()
    payload = {
        "clientId": client_id,
        "amount": 1000,
        "issueDate": (today - timedelta(days=10)).isoformat(),
        "dueDate": (today + timedelta(days=5)).isoformat(),
        "status": "draft",
        "notes": "",
        **overrides,
    }
    r = env.client.post("/api/v1/finance/invoices", json=payload, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


class TestInvoiceCrud:
    def test_create_list_get_update_delete(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        inv = _invoice(env, h, client["id"], amount=2500.5, notes="December retainer")
        assert inv["status"] == "draft"
        assert inv["amount"] == 2500.5

        listed = env.client.get("/api/v1/finance/invoices", headers=h).json()
        assert [i["id"] for i in listed["items"]] == [inv["id"]]

        got = env.client.get(f"/api/v1/finance/invoices/{inv['id']}", headers=h).json()
        assert got["notes"] == "December retainer"

        patched = env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}",
            json={"status": "sent"},
            headers=h,
        )
        assert patched.status_code == 200, patched.text
        assert patched.json()["status"] == "sent"
        assert patched.json()["paidAt"] is None

        paid = env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}", json={"status": "paid"}, headers=h
        ).json()
        assert paid["status"] == "paid"
        assert paid["paidAt"] is not None

        # un-pay returns to sent and clears paidAt
        sent_again = env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}", json={"status": "sent"}, headers=h
        ).json()
        assert sent_again["status"] == "sent"
        assert sent_again["paidAt"] is None

        deleted = env.client.delete(f"/api/v1/finance/invoices/{inv['id']}", headers=h)
        assert deleted.status_code == 204
        assert (
            env.client.get(f"/api/v1/finance/invoices/{inv['id']}", headers=h).status_code
            == 404
        )

    def test_overdue_is_derived_from_due_date(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        past = (datetime.now(UTC).date() - timedelta(days=3)).isoformat()
        inv = _invoice(env, h, client["id"], dueDate=past, status="sent")
        assert inv["status"] == "overdue"
        assert inv["storedStatus"] == "sent"

        # filter by the derived status
        listed = env.client.get("/api/v1/finance/invoices?status=overdue", headers=h).json()
        assert [i["id"] for i in listed["items"]] == [inv["id"]]

        # paying it clears overdue
        paid = env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}", json={"status": "paid"}, headers=h
        ).json()
        assert paid["status"] == "paid"

    def test_validation_errors(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        today = datetime.now(UTC).date().isoformat()

        bad_amount = env.client.post(
            "/api/v1/finance/invoices",
            json={"clientId": client["id"], "amount": 0,
                  "issueDate": today, "dueDate": today},
            headers=h,
        )
        assert bad_amount.status_code == 422

        bad_date = env.client.post(
            "/api/v1/finance/invoices",
            json={"clientId": client["id"], "amount": 10,
                  "issueDate": "not-a-date", "dueDate": today},
            headers=h,
        )
        assert bad_date.status_code == 422

        bad_status = env.client.get(
            "/api/v1/finance/invoices?status=weird", headers=h
        )
        assert bad_status.status_code == 422

        inv = _invoice(env, h, client["id"])
        no_changes = env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}", json={}, headers=h
        )
        assert no_changes.status_code == 422

        # unknown client rejected
        ghost = env.client.post(
            "/api/v1/finance/invoices",
            json={"clientId": "no-such-client", "amount": 10,
                  "issueDate": today, "dueDate": today},
            headers=h,
        )
        assert ghost.status_code == 404

    def test_invoice_actions_are_audited(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        inv = _invoice(env, h, client["id"])
        env.client.patch(
            f"/api/v1/finance/invoices/{inv['id']}", json={"status": "sent"}, headers=h
        )
        env.client.delete(f"/api/v1/finance/invoices/{inv['id']}", headers=h)
        actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
        assert "invoice.created" in actions
        assert "invoice.updated" in actions
        assert "invoice.deleted" in actions


class TestFinancePermissions:
    def test_employee_denied_every_finance_route(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        inv = _invoice(env, h, client["id"])
        emp_token, _ = _employee(env, aid)
        eh = env.headers(emp_token)

        for method, path, body in [
            ("GET", "/api/v1/finance/invoices", None),
            ("POST", "/api/v1/finance/invoices",
             {"clientId": client["id"], "amount": 10,
              "issueDate": "2026-12-01", "dueDate": "2026-12-31"}),
            ("GET", f"/api/v1/finance/invoices/{inv['id']}", None),
            ("PATCH", f"/api/v1/finance/invoices/{inv['id']}", {"status": "sent"}),
            ("DELETE", f"/api/v1/finance/invoices/{inv['id']}", None),
            ("GET", "/api/v1/finance/reminders", None),
            ("GET", "/api/v1/finance/profitability", None),
            ("GET", "/api/v1/finance/retainers", None),
            ("PATCH", f"/api/v1/finance/clients/{client['id']}/retainer",
             {"retainerMonthly": 100}),
        ]:
            r = env.client.request(method, path, json=body, headers=eh)
            assert r.status_code == 403, f"{method} {path} → {r.status_code}"
            assert r.json()["error"]["code"] == "FORBIDDEN"

    def test_owner_can_toggle_finance_read_for_employee(self, env):
        # employee with finance:read override can read but still not write
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)
        _invoice(env, h, client["id"])
        emp_token, emp = _employee(env, aid, permissions={"finance:read": True})
        eh = env.headers(emp_token)

        read = env.client.get("/api/v1/finance/invoices", headers=eh)
        assert read.status_code == 200
        write = env.client.post(
            "/api/v1/finance/invoices",
            json={"clientId": client["id"], "amount": 5,
                  "issueDate": "2026-12-01", "dueDate": "2026-12-31"},
            headers=eh,
        )
        assert write.status_code == 403


class TestTenantIsolation:
    def test_agency_b_cannot_touch_agency_a_invoices(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        ha, hb = env.headers(token_a), env.headers(token_b)
        client_a = _client(env, ha, name="A Client")
        inv = _invoice(env, ha, client_a["id"])

        assert env.client.get(f"/api/v1/finance/invoices/{inv['id']}", headers=hb).status_code == 404
        assert (
            env.client.patch(
                f"/api/v1/finance/invoices/{inv['id']}", json={"amount": 1}, headers=hb
            ).status_code
            == 404
        )
        assert (
            env.client.delete(f"/api/v1/finance/invoices/{inv['id']}", headers=hb).status_code
            == 404
        )
        listed_b = env.client.get("/api/v1/finance/invoices", headers=hb).json()
        assert listed_b["items"] == []
        # B cannot set A's client retainer either
        assert (
            env.client.patch(
                f"/api/v1/finance/clients/{client_a['id']}/retainer",
                json={"retainerMonthly": 1},
                headers=hb,
            ).status_code
            == 404
        )


class TestReminders:
    def test_overdue_and_due_soon_with_copy_messages(self, env):
        token, _ = _admin(env)
        h = env.headers(token)
        client = _client(env, h, name="Beta LLP")
        today = datetime.now(UTC).date()
        overdue = _invoice(
            env, h, client["id"], amount=900,
            dueDate=(today - timedelta(days=2)).isoformat(), status="sent",
        )
        due_soon = _invoice(
            env, h, client["id"], amount=400,
            dueDate=(today + timedelta(days=3)).isoformat(), status="sent",
        )
        far_future = _invoice(
            env, h, client["id"], amount=100,
            dueDate=(today + timedelta(days=30)).isoformat(), status="sent",
        )
        paid = _invoice(
            env, h, client["id"], amount=50,
            dueDate=(today - timedelta(days=5)).isoformat(), status="paid",
        )

        items = env.client.get("/api/v1/finance/reminders", headers=h).json()["items"]
        by_id = {i["id"]: i for i in items}
        assert overdue["id"] in by_id
        assert due_soon["id"] in by_id
        assert far_future["id"] not in by_id
        assert paid["id"] not in by_id
        assert by_id[overdue["id"]]["kind"] == "overdue"
        assert by_id[due_soon["id"]]["kind"] == "due_soon"
        msg = by_id[overdue["id"]]["message"]
        assert "Beta LLP" in msg
        assert "$900.00" in msg
        assert "was due on" in msg
        assert "is due on" in by_id[due_soon["id"]]["message"]
        # overdue sorts first
        assert items[0]["id"] == overdue["id"]


class TestRetainersAndProfitability:
    def test_set_retainer_and_visibility(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)

        r = env.client.patch(
            f"/api/v1/finance/clients/{client['id']}/retainer",
            json={"retainerMonthly": 1500},
            headers=h,
        )
        assert r.status_code == 200, r.text
        assert r.json()["retainerMonthly"] == 1500

        retainers = env.client.get("/api/v1/finance/retainers", headers=h).json()["items"]
        row = next(x for x in retainers if x["clientId"] == client["id"])
        assert row["retainerMonthly"] == 1500

        # retainer is NOT exposed on the clients surface (finance:read only)
        client_out = env.client.get(f"/api/v1/clients/{client['id']}", headers=h).json()
        assert "retainerMonthly" not in client_out

        actions = [e["action"] for e in env.audit.activity_logs.get(aid, [])]
        assert "retainer.changed" in actions

        # invalid retainer rejected
        bad = env.client.patch(
            f"/api/v1/finance/clients/{client['id']}/retainer",
            json={"retainerMonthly": -5},
            headers=h,
        )
        assert bad.status_code == 422

    def test_profitability_math(self, env):
        token, aid = _admin(env)
        h = env.headers(token)
        client = _client(env, h)

        r = env.client.patch(
            f"/api/v1/finance/clients/{client['id']}/retainer",
            json={"retainerMonthly": 1000},
            headers=h,
        )
        assert r.status_code == 200, r.text

        # employee with a $50/h cost rate logs 4h on that client this month
        emp_token, _ = _employee(env, aid, costRateHourly=50)
        today = datetime.now(UTC).date().isoformat()
        logged = env.client.post(
            "/api/v1/time-entries",
            json={"date": today, "hours": 4, "note": "design",
                  "clientId": client["id"]},
            headers=env.headers(emp_token),
        )
        assert logged.status_code == 201, logged.text

        body = env.client.get("/api/v1/finance/profitability", headers=h).json()
        row = next(x for x in body["clients"] if x["clientId"] == client["id"])
        assert row["retainerMonthly"] == 1000
        assert row["hours"] == 4
        assert row["cost"] == 200  # 4h × $50
        assert row["profit"] == 800
        assert row["marginPct"] == 80.0
        assert body["totals"]["retainer"] == 1000
        assert body["totals"]["cost"] == 200
        assert body["totals"]["profit"] == 800

        # time without a clientId never pollutes per-client rows
        env.client.post(
            "/api/v1/time-entries",
            json={"date": today, "hours": 3, "note": "admin work"},
            headers=env.headers(emp_token),
        )
        body = env.client.get("/api/v1/finance/profitability", headers=h).json()
        row = next(x for x in body["clients"] if x["clientId"] == client["id"])
        assert row["hours"] == 4
        assert body["totals"]["cost"] == 200

    def test_profitability_rejects_bad_month(self, env):
        token, _ = _admin(env)
        r = env.client.get(
            "/api/v1/finance/profitability?month=2026-13", headers=env.headers(token)
        )
        assert r.status_code == 422

"""Activity log viewer API (§17.6): owner browses/filters the append-only
agency trail; employees are denied; tenant isolation; pagination."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    uid = f"emp-{uuid.uuid4().hex[:6]}"
    token = env.register_user(uid, role="employee", agency_id=aid)
    return token, uid


def _seed(env, aid, **entry) -> None:
    env.audit.append_activity(aid, entry)


def test_owner_gets_activity_newest_first_and_serialized(env):
    token, aid = _admin(env)
    h = env.headers(token)
    _seed(env, aid, action="task.created", actorUid="u1", targetId="t1")
    _seed(env, aid, action="report.reviewed", actorUid="u2", targetId="t2")

    res = env.client.get("/api/v1/activity-logs", headers=h)
    assert res.status_code == 200
    body = res.json()
    assert [e["action"] for e in body["items"]] == ["report.reviewed", "task.created"]
    assert all(e["agencyId"] == aid for e in body["items"])
    assert isinstance(body["items"][0]["createdAt"], str)
    assert body["nextCursor"] is None


def test_employee_is_denied(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    emp_token, _uid = _employee(env, aid)
    # employee is NOT agencyAdmin → require_role("agencyAdmin") → 403
    res = env.client.get("/api/v1/activity-logs", headers=env.headers(emp_token))
    assert res.status_code == 403


def test_filter_by_action_and_actor(env):
    token, aid = _admin(env)
    h = env.headers(token)
    _seed(env, aid, action="task.created", actorUid="u1")
    _seed(env, aid, action="task.created", actorUid="u2")
    _seed(env, aid, action="invoice.paid", actorUid="u1")

    by_action = env.client.get(
        "/api/v1/activity-logs", params={"action": "task.created"}, headers=h
    ).json()
    assert [e["action"] for e in by_action["items"]] == ["task.created", "task.created"]

    by_actor = env.client.get(
        "/api/v1/activity-logs", params={"actorUid": "u2"}, headers=h
    ).json()
    assert [e["actorUid"] for e in by_actor["items"]] == ["u2"]

    both = env.client.get(
        "/api/v1/activity-logs", params={"action": "invoice.paid", "actorUid": "u1"}, headers=h
    ).json()
    assert [e["action"] for e in both["items"]] == ["invoice.paid"]

    none = env.client.get(
        "/api/v1/activity-logs", params={"action": "nope"}, headers=h
    ).json()
    assert none["items"] == []


def test_pagination_cursor(env):
    token, aid = _admin(env)
    h = env.headers(token)
    for _ in range(3):
        _seed(env, aid, action="task.created", actorUid="u1")

    page1 = env.client.get("/api/v1/activity-logs", params={"limit": 2}, headers=h).json()
    assert len(page1["items"]) == 2
    assert page1["nextCursor"]

    page2 = env.client.get(
        "/api/v1/activity-logs", params={"limit": 2, "cursor": page1["nextCursor"]}, headers=h
    ).json()
    assert len(page2["items"]) == 1
    assert page2["nextCursor"] is None
    ids = {e["id"] for e in page1["items"]} | {e["id"] for e in page2["items"]}
    assert len(ids) == 3  # no overlap between pages


def test_tenant_isolation(env):
    token_a, aid_a = _admin(env)
    token_b, aid_b = _admin(env)
    _seed(env, aid_a, action="a-only", actorUid="uA")
    _seed(env, aid_b, action="b-only", actorUid="uB")

    body_a = env.client.get("/api/v1/activity-logs", headers=env.headers(token_a)).json()
    assert [e["action"] for e in body_a["items"]] == ["a-only"]

    body_b = env.client.get("/api/v1/activity-logs", headers=env.headers(token_b)).json()
    assert [e["action"] for e in body_b["items"]] == ["b-only"]


def test_limit_validation(env):
    token, _aid = _admin(env)
    h = env.headers(token)
    assert env.client.get("/api/v1/activity-logs", params={"limit": 0}, headers=h).status_code == 422
    assert (
        env.client.get("/api/v1/activity-logs", params={"limit": 101}, headers=h).status_code
        == 422
    )

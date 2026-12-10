"""Live Links per client — https-only hygiene, RBAC, tenant isolation, XSS."""

from __future__ import annotations

import uuid


def _admin(env):
    aid = f"ag-{uuid.uuid4().hex[:8]}"
    env.add_agency(aid, status="active")
    token = env.register_user(f"admin-{uuid.uuid4().hex[:6]}", role="agencyAdmin", agency_id=aid)
    return token, aid


def _employee(env, aid):
    return env.register_user(f"emp-{uuid.uuid4().hex[:6]}", role="employee", agency_id=aid)


def _client(env, token, name="Acme Co"):
    r = env.client.post(
        "/api/v1/clients", json={"name": name}, headers=env.headers(token)
    )
    assert r.status_code == 201, r.text
    return r.json()


def _add_link(env, token, client_id, **extra):
    body = {"label": "Meta Ads Manager", "url": "https://ads.facebook.com/manage", "kind": "meta_ads"}
    body.update(extra)
    return env.client.post(
        f"/api/v1/clients/{client_id}/links", json=body, headers=env.headers(token)
    )


class TestLiveLinks:
    def test_add_list_and_delete(self, env):
        token, _ = _admin(env)
        client = _client(env, token)

        r = _add_link(env, token, client["id"])
        assert r.status_code == 201, r.text
        link = r.json()
        assert link["kind"] == "meta_ads"
        assert link["url"] == "https://ads.facebook.com/manage"

        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert len(got["liveLinks"]) == 1
        assert got["liveLinks"][0]["id"] == link["id"]

        # second link + list order preserved
        _add_link(env, token, client["id"], label="GA4", url="https://analytics.google.com", kind="ga4")
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert [lnk["kind"] for lnk in got["liveLinks"]] == ["meta_ads", "ga4"]

        # delete one
        assert env.client.delete(
            f"/api/v1/clients/{client['id']}/links/{link['id']}",
            headers=env.headers(token),
        ).status_code == 204
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert len(got["liveLinks"]) == 1
        # deleting again → 404
        assert env.client.delete(
            f"/api/v1/clients/{client['id']}/links/{link['id']}",
            headers=env.headers(token),
        ).status_code == 404

    def test_all_supported_kinds(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        kinds = [
            "meta_ads", "google_ads", "ga4", "search_console", "pagespeed",
            "instagram", "facebook", "linkedin", "tiktok", "youtube",
            "drive", "canva", "figma", "other",
        ]
        for kind in kinds:
            r = _add_link(
                env, token, client["id"],
                label=kind, url=f"https://example.com/{kind}", kind=kind,
            )
            assert r.status_code == 201, f"{kind}: {r.text}"
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert len(got["liveLinks"]) == 14

    def test_link_limit(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        for i in range(20):
            r = _add_link(
                env, token, client["id"],
                label=f"L{i}", url=f"https://example.com/{i}",
            )
            assert r.status_code == 201
        r = _add_link(env, token, client["id"], label="one too many",
                      url="https://example.com/21")
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "LINK_LIMIT"


class TestUrlSecurity:
    def test_malicious_urls_rejected(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        bad_urls = [
            "javascript:alert(document.cookie)",
            "javascript:alert(1)//",
            "data:text/html,<script>alert(1)</script>",
            "vbscript:msgbox(1)",
            "http://insecure.example.com",  # http not allowed
            "ftp://files.example.com",
            "//protocol-relative.example.com",
            "https://user:pass@secret.example.com",  # credentials banned
            "",
            "not-a-url",
        ]
        for url in bad_urls:
            r = _add_link(env, token, client["id"], url=url)
            assert r.status_code == 422, f"{url!r} should be rejected, got {r.status_code}"
            assert r.json()["error"]["code"] in ("INVALID_URL", "VALIDATION_ERROR")

        # nothing stored
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert got["liveLinks"] == []

    def test_valid_https_urls_accepted(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        good = [
            "https://ads.facebook.com/manage",
            "https://analytics.google.com/analytics",
            "https://search.google.com/search-console",
            "https://pagespeed.web.dev/",
            "https://drive.google.com/drive/my-drive",
            "https://www.figma.com/files/",
            "https://example.com/path?query=1&x=2#frag",
        ]
        for url in good:
            r = _add_link(env, token, client["id"], url=url)
            assert r.status_code == 201, f"{url!r} rejected: {r.text}"

    def test_oversized_label_and_url_rejected(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        r = _add_link(env, token, client["id"], label="x" * 81)
        assert r.status_code == 422
        r = _add_link(env, token, client["id"], url="https://example.com/" + "a" * 2100)
        assert r.status_code == 422

    def test_unknown_kind_rejected(self, env):
        token, _ = _admin(env)
        client = _client(env, token)
        r = _add_link(env, token, client["id"], kind="myspace")
        assert r.status_code == 422

    def test_xss_label_roundtrips_as_text(self, env):
        """Stored verbatim as data — rendered as text by React, never executed."""
        token, _ = _admin(env)
        client = _client(env, token)
        payload = '<img src=x onerror=alert("xss")><script>alert(1)</script>'
        r = _add_link(env, token, client["id"], label=payload,
                      url="https://example.com")
        assert r.status_code == 201, r.text
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(token)
        ).json()
        assert got["liveLinks"][0]["label"] == payload  # byte-for-byte, as TEXT


class TestRbacAndIsolation:
    def test_employee_can_read_but_not_write(self, env):
        admin, aid = _admin(env)
        emp = _employee(env, aid)
        client = _client(env, admin)
        _add_link(env, admin, client["id"])

        # employee sees links through the client read
        got = env.client.get(
            f"/api/v1/clients/{client['id']}", headers=env.headers(emp)
        )
        assert got.status_code == 200
        assert len(got.json()["liveLinks"]) == 1

        # but cannot add or remove (clients:write is owner-only by default)
        assert _add_link(env, emp, client["id"], label="x",
                         url="https://example.com").status_code == 403
        link_id = got.json()["liveLinks"][0]["id"]
        assert env.client.delete(
            f"/api/v1/clients/{client['id']}/links/{link_id}",
            headers=env.headers(emp),
        ).status_code == 403

    def test_tenant_isolation(self, env):
        token_a, _ = _admin(env)
        token_b, _ = _admin(env)
        client_a = _client(env, token_a)
        link = _add_link(env, token_a, client_a["id"]).json()

        # B cannot read A's client (404), add to it, or delete its link
        assert env.client.get(
            f"/api/v1/clients/{client_a['id']}", headers=env.headers(token_b)
        ).status_code == 404
        assert _add_link(env, token_b, client_a["id"]).status_code == 404
        assert env.client.delete(
            f"/api/v1/clients/{client_a['id']}/links/{link['id']}",
            headers=env.headers(token_b),
        ).status_code == 404
        # A still has the link
        got = env.client.get(
            f"/api/v1/clients/{client_a['id']}", headers=env.headers(token_a)
        ).json()
        assert len(got["liveLinks"]) == 1

    def test_link_id_from_other_client_404(self, env):
        token, _ = _admin(env)
        c1 = _client(env, token, name="One")
        c2 = _client(env, token, name="Two")
        link = _add_link(env, token, c1["id"]).json()
        # same agency, wrong client → 404
        assert env.client.delete(
            f"/api/v1/clients/{c2['id']}/links/{link['id']}",
            headers=env.headers(token),
        ).status_code == 404

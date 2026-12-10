# Security — Nuavantra Tech

This document covers the threat model (OWASP Top 10 mapping), what is implemented, the
pre-production checklist, and the incident-response runbook.

## 1. Threat model (OWASP Top 10 mapping)

| OWASP risk | Our control |
|---|---|
| **A01 Broken access control** | Central `require_role` / `require_permission` dependencies (deny by default); `agencyId` comes **only** from verified Firebase custom claims, never from bodies/URLs; every repository function takes `agency_id` explicitly; Firestore rules deny all direct client access except two read-only paths; automated cross-tenant tests for every endpoint family; superAdmin sees metadata/counts only. |
| **A02 Cryptographic failures** | HTTPS everywhere (HSTS in production); MFA (TOTP) secrets encrypted at rest with Fernet; invite tokens stored as SHA-256 hashes only; recovery codes stored hashed; service-account JSON only in environment variables. |
| **A03 Injection** | No string-built queries (repository layer + Firestore API); Pydantic `extra="forbid"` strict payloads; document IDs validated against `^[A-Za-z0-9_-]{1,128}$`; CSV import hardened in Phase 3 (formula-injection prefixing, row/hash limits). |
| **A04 Insecure design** | Multi-tenant isolation designed in (scoped collections, claims-based authz); password policy enforced client-side with server-side verification of `email_verified`; single-use expiring invite tokens; superAdmin promotion only via local script — **no API path exists**. |
| **A05 Security misconfiguration** | Strict CORS allowlist (never `*`); security headers middleware (CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, COOP, HSTS) on **both** FastAPI and Vercel (`frontend/vercel.json`); docs disabled in production; separate dev/prod Firebase projects; Firebase App Check (reCAPTCHA v3) verified on the API (`X-Firebase-AppCheck`, `APP_CHECK_ENFORCED`). |
| **A06 Vulnerable components** | Pinned dependency versions + lockfiles; `npm audit` + `pip-audit` + Dependabot + CodeQL in CI; gitleaks secret scanning. **Phase 5 result: `pip-audit` 0 known vulnerabilities (fastapi 0.166 / starlette 1.10 / cryptography 51 / python-dotenv 1.2.4), `npm audit` 0 vulnerabilities (react-router 7.18.7, zod 4.6.7, vitest 4.1.11, grpc-js override 1.14.7).** |
| **A07 Identification & authentication failures** | Firebase Auth (managed) + email verification required before any API access; generic auth errors (no account enumeration); rate limiting (stricter on auth/invite endpoints); refresh-token revocation on role change/deactivation/password change; idle auto-logout at 30 min; TOTP 2FA mandatory for superAdmin, optional for agencyAdmin. |
| **A08 Software & data integrity failures** | Bearer tokens in the `Authorization` header (no cookies → classic CSRF does not apply); no `dangerouslySetInnerHTML`; server-generated IDs and timestamps; append-only audit logs; migrations are versioned/idempotent and refuse production without approval. |
| **A09 Logging & monitoring failures** | Structured JSON logs with request IDs; secrets/personal data redaction; audit trails for login, role changes, invites, suspensions, status changes; platform audit log visible to superAdmin. |
| **A10 SSRF** | No server-side fetching of user URLs in Phase 1; safe-URL validation (https-only, no `javascript:`/`data:`, length cap, optional domain allowlist) on every link field. |

## 2. Implemented in Phase 1

- ID-token verification on **every** request (signature, expiry, audience; revocation check on
  sensitive actions), `email_verified` enforced centrally.
- Custom-claim RBAC (`superAdmin`, `agencyAdmin`, `employee`) written only by the backend;
  claims⇄profile consistency check rejects stale tokens immediately after a role change.
- Status gates on every request: disabled user, pending/suspended/deleted agency.
- Central permission matrix (`app/core/permissions.py`) with per-employee toggles.
- Rate limiting per IP (auth) and per user+IP (general), with `429` error envelope.
- 1 MB request-size cap; error envelope with no stack traces; structured logs redacted.
- Firestore rules: deny-all + exactly two read-only realtime paths (unit tests in
  `frontend/tests/rules/`, run in CI against the emulator).
- Invite tokens: 32-byte random, SHA-256 at rest, single-use, 7-day expiry, revoke support.
- TOTP 2FA (pyotp) with Fernet-encrypted secrets and hashed recovery codes.
- Security headers + CSP middleware; CORS allowlist; OpenAPI disabled when `DOCS_ENABLED=false`.

## 2b. Phase 5 hardening verification (brief §14)

Every item verified against the running code + automated tests (backend suite,
frontend suite, rules suite — see the test report for where each ran).

| §14 item | Result | Evidence |
|---|---|---|
| Tenant isolation on every endpoint | **PASS** | `agency_id` only from verified claims (`agency_scope`); no non-platform router accepts `agencyId` from path/body (grep audit); cross-tenant tests in `test_rbac.py`, `test_clients_services.py`, `test_invites.py`, `test_tasks.py`, `test_export.py` |
| Role escalation | **PASS** | Roles written only by backend (register hardcodes `agencyAdmin`, invite hardcodes `employee`); **no API can create/promote `superAdmin`** (script only); `platform:manage` filtered from employee toggles; owner cannot change own role (`test_rbac.py`) |
| Invite token reuse / expiry | **PASS** | SHA-256 at rest, single-use, 7-day expiry, revoke — `test_invites.py` (reuse → 409, expired → 410, unknown → 404) |
| Token revocation on role change / deactivation | **PASS** | Claims⇄profile consistency rejects stale tokens next request; `revoke_sessions` on role change, deactivation, agency suspend/soft-delete — `test_auth_gates.py`, `test_rbac.py`, `test_platform_panel.py` |
| Rate limits | **PASS** | slowapi per-IP (auth) and per-user+IP (API), stricter buckets for invites/CSV/exports; 429 envelope tested (`test_security.py`) |
| Security headers + CSP (FastAPI + Vercel) | **PASS** | Backend middleware (CSP, DENY, nosniff, Referrer-Policy, Permissions-Policy, COOP, HSTS) tested in `test_health.py`; identical set in `frontend/vercel.json` |
| CORS allowlist | **PASS** | Explicit origin list, never `*`; `test_security.py::test_cors_allowlist` |
| CSV safety | **PASS** | Formula-injection prefixing on import **and** export (`metrics_csv.sanitize_text`), 2 MB cap, row caps — `test_metrics.py`, `test_export.py` |
| URL safety | **PASS** | `validate_safe_url` (https-only, no `javascript:`/`data:`/`vbscript:`, length cap) on every link field — `test_security.py`, `test_live_links.py` |
| XSS in every text field | **PASS** | React auto-escaping + **zero** `dangerouslySetInnerHTML`; stored `<script>` payloads round-trip as text (`test_reporting.py`, `test_approvals.py`, `test_live_links.py`); CSV cells sanitized |
| No stack traces in errors | **PASS** | `test_security.py` asserts clean envelopes for validation errors and unhandled 500s |
| Secrets never logged | **PASS** | Grep audit of all `logger.*`/`log_event` calls: tokens/passwords/keys never logged (invite logs are SHA-256 hashes); App Check verifier logs only failure type, never the token |
| `pip-audit` | **PASS** | 0 known vulnerabilities (after upgrading fastapi/starlette/cryptography/python-dotenv) |
| `npm audit` | **PASS** | 0 vulnerabilities (after react-router 7, zod 4, vitest 4, grpc-js/pwa/glob overrides) |
| Secret scan | **PASS** | Pattern sweep (AWS keys, OpenAI-style keys, private keys, Google API keys) across code/docs = no matches; gitleaks runs in CI (`.github/workflows/ci.yml`) |
| Ad-spend privacy (Phase 5) | **PASS** | `adSpend:read` opt-in; spend **and** spend-derived ratios (cpc/cpm/cpl/roas) redacted from list/get/aggregate/CSV without it; spend-based ordering defeated — `test_permission_toggles.py` |
| Own-entry editing window (Phase 5) | **PASS** | Employees edit own daily reports/time entries for 24 h only (409 `EDIT_WINDOW_CLOSED`); owners exempt — `test_permission_toggles.py` |
| App Check (Phase 5) | **PASS** (wired; enforcement opt-in) | Frontend attaches `X-Firebase-AppCheck`; backend verifies and rejects invalid tokens even when not enforcing; `APP_CHECK_ENFORCED=true` makes the header mandatory — `test_app_check.py` |

## 3. Pre-production checklist (run before first real users)

- [ ] Both Firebase projects created; authorized domains + API-key referrer restrictions set
- [ ] App Check enabled and **enforced** on Auth and Firestore
- [ ] reCAPTCHA v3 site key set as `VITE_RECAPTCHA_V3_SITE_KEY` (frontend) and App Check
      reCAPTCHA provider registered in the Firebase console; then `APP_CHECK_ENFORCED=true`
      on the backend (health endpoint stays open; verified by `tests/test_app_check.py`)
- [ ] `firebase deploy --only firestore:rules,firestore:indexes` for the target env
- [ ] `DOCS_ENABLED=false`, `APP_ENV=production`, HSTS active (middleware adds it automatically)
- [ ] Cloudflare: SSL Full (strict), managed WAF rules, bot protection, rate-limit rules
- [ ] Render + Vercel env vars set from a secret manager; service account is least-privilege
- [ ] `MFA_ENCRYPTION_KEY` generated per environment and stored as a secret
- [ ] First superAdmin created via script **and** TOTP enrolled
- [ ] CI green on `main` (lint, types, tests, rules tests, audits, gitleaks)
- [ ] Manual test of: signup → verify → register, invite → join, suspend blocks members,
      role change forces re-login, rate limit returns 429 envelope
- [ ] Backup/restore drill: export a test agency's data (data-export flow ships in Phase 4)

## 4. Incident response runbook

1. **Detect** — alert on: spike of 401/403s, audit-log anomalies, gitleaks/Dependabot alert,
   user report of unauthorized access.
2. **Contain**
   - Suspected token/credential leak → rotate `MFA_ENCRYPTION_KEY`, regenerate service account,
     revoke sessions (`revoke_refresh_tokens` for affected users), suspend affected agencies from
     the platform panel.
   - Compromised account → disable the user, revoke sessions, force password reset.
   - Widespread attack → Cloudflare "Under Attack" mode + enable maintenance banner
     (`platformSettings/global`).
3. **Eradicate** — remove malicious code, rotate all secrets that were reachable, verify rules.
4. **Recover** — restore from last known-good deploy; confirm with health endpoint + smoke tests
   (signup, login, invite, platform panel).
5. **Learn** — write the timeline into `platformAuditLogs`, update this document and the
   permission matrix if a gap was found, and ship the regression test that would have caught it.

Report security issues privately to **hello@nuavantra.tech** rather than a public issue.

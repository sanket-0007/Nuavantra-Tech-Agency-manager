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
| **A05 Security misconfiguration** | Strict CORS allowlist (never `*`); security headers middleware (CSP, X-Frame-Options DENY, nosniff, Referrer-Policy, Permissions-Policy, COOP, HSTS); docs disabled in production; separate dev/prod Firebase projects. |
| **A06 Vulnerable components** | Pinned dependency versions + lockfiles; `npm audit` + `pip-audit` + Dependabot + CodeQL in CI; gitleaks secret scanning. |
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

## 3. Pre-production checklist (run before first real users)

- [ ] Both Firebase projects created; authorized domains + API-key referrer restrictions set
- [ ] App Check enabled and **enforced** on Auth and Firestore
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

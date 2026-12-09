# Nuavantra Tech — Pre-Launch Checklist

Work top to bottom before the first production deploy. Items marked **[auto]** are already
enforced by CI/tests; verify the rest manually. Do not deploy without explicit approval.

## 1. Firebase (production project)

- [ ] `nuavantra-prod` created; **Email/Password** sign-in enabled; Firestore in production mode.
- [ ] Firestore **rules + indexes deployed**: `firebase deploy --only firestore:rules,firestore:indexes --project nuavantra-prod` (37 composite indexes).
- [ ] Rules tests passed on the **official emulator in CI** (job `firestore-rules`) before deploy.
- [ ] Web app registered; config copied into Vercel `VITE_*` vars.
- [ ] Service account generated → backend env only (base64), never committed **[auto: Gitleaks]**.
- [ ] **App Check**: reCAPTCHA Enterprise site key in `VITE_RECAPTCHA_V3_SITE_KEY`; enforce on Auth + Firestore per [`SECURITY.md`](../SECURITY.md); set `APP_CHECK_ENFORCED=true` only after the frontend ships the key.
- [ ] API key restricted (HTTP referrer) + **Authorized domains** limited to real domains.
- [ ] Billing/alerts set if you expect to leave the Spark free tier.

## 2. Backend (Render)

- [ ] `APP_ENV=production`, `DOCS_ENABLED=false` (verified: `/docs` → 404) **[auto: test]**.
- [ ] `MFA_ENCRYPTION_KEY` set (Fernet key; TOTP secrets won’t store without it).
- [ ] `ALLOWED_ORIGINS` = only the real frontend origin(s) (CORS allowlist) **[auto: tests]**.
- [ ] Rate limits tuned (`RATE_LIMIT_*`) for production traffic.
- [ ] `LOG_LEVEL` set; confirm **no secrets appear in logs** (invite tokens are SHA-256) **[auto: §14]**.
- [ ] Health check path `/api/v1/health`; start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
- [ ] Migrations run once (`python migrations/runner.py` — refuses production; run via a controlled job) if the schema requires it.
- [ ] First super admin created via `scripts/create_superadmin.py --email … --enroll-totp` (script runs locally against prod project — deliberate, audited, no API).

## 3. Frontend (Vercel)

- [ ] Deploy root `frontend/`, Vite build, output `dist`.
- [ ] All `VITE_*` vars set for the prod project (no dev values).
- [ ] `vercel.json` security headers + CSP active (spot-check browser devtools) **[auto: config]**.
- [ ] SPA rewrites: deep links (`/admin`, `/join/<token>`, …) return `index.html`.
- [ ] PWA service worker not caching stale auth state (hard-refresh test after deploy).

## 4. DNS / Cloudflare

- [ ] Apex/`www` → Vercel, `api.` → Render; SSL **Full (strict)**.
- [ ] Managed WAF + bot protection + rate limiting enabled.
- [ ] Email sending path (Firebase action emails) uses an authorized domain.

## 5. Accounts & access

- [ ] Super admin: unique password + **TOTP 2FA confirmed on a real authenticator** (login shows the MFA gate once).
- [ ] No other `superAdmin` accounts (`--demote-existing` if rotating).
- [ ] Agency approval flow decision: manual approval on/off (`/nuavantra-admin/settings`).
- [ ] Signups on/off as intended; maintenance banner off (or message ready).

## 6. Security sign-off

- [ ] OWASP Top 10 + brief §14 table all PASS — see [`SECURITY.md`](../SECURITY.md) §2b.
- [ ] `pip-audit` = 0, `npm audit` = 0, Gitleaks clean **[auto: CI]**.
- [ ] Pen-test pass on: tenant isolation, invite reuse, role escalation, token revocation, rate limits, CSV/URL injection, XSS fields, export re-auth.
- [ ] Incident runbook reviewed (`SECURITY.md` §5).

## 7. Tests before tag

- [ ] Full local gate: `make lint test test-rules test-integration test-e2e` — all green.
- [ ] CI green on the release commit (backend, frontend, rules on official emulator, integration, audits).
- [ ] Numbers recorded in [`TEST_RESULTS.md`](TEST_RESULTS.md).

## 8. Data & ops

- [ ] Backup/restore procedure rehearsed once ([`BACKUP_RESTORE.md`](BACKUP_RESTORE.md)).
- [ ] Free-plan usage thresholds understood (50 K reads / 20 K writes per day on Spark; the Super Admin dashboard warns near limits).
- [ ] Render free-tier sleep behavior accepted (cold starts) or plan upgraded.
- [ ] Support/contact address shown in the maintenance banner and footer.
- [ ] Privacy: Super Admin views confirmed to be **counts/metadata only** (no agency client content).

## 9. Final go/no-go

- [ ] Product owner explicitly approves the deploy (brief §0: **no deploys without approval**).
- [ ] Rollback plan noted: Vercel instant rollback, Render rollback, Firebase rules redeploy of the previous version.

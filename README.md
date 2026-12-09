# Nuavantra Tech

**Nuavantra Tech** is a multi-tenant SaaS platform where any digital marketing agency owner can
create an account and run their entire agency from one place — clients, tasks, approvals, team
workload, campaign performance and finance. Nuavantra Tech (the platform company) gets a
Super Admin panel to manage all signed-up agencies.

> **Status: Phase 5 complete** — super admin panel, security hardening review (OWASP Top 10 +
> brief §14, all PASS in [`SECURITY.md`](SECURITY.md)), full test pass (backend, integration,
> Firestore rules, frontend, Playwright e2e) and documentation. **Nothing has been deployed**;
> follow §7 below when you are ready (deploy only with explicit approval).

## Repository layout

```
/frontend    React + TypeScript + Vite + Tailwind + shadcn-style UI (PWA, TanStack Query)
/backend     Python 3.11 + FastAPI + Pydantic v2 + Firebase Admin SDK (REST /api/v1)
/firebase    firestore.rules, firestore.indexes.json, firebase.json (emulator config)
/.github     CI workflow (lint, type-check, tests, rules on official emulator, audits, gitleaks)
/docs        ARCHITECTURE.md, PERMISSIONS.md, TEST_RESULTS.md, PRE_LAUNCH_CHECKLIST.md
SECURITY.md  threat model, pre-production checklist, incident response runbook (repo root)
```

## 1. Prerequisites (from zero, per OS)

| Tool | Version | Windows (PowerShell) | macOS | Linux (Debian/Ubuntu) |
|---|---|---|---|---|
| Node.js | 22+ | `winget install OpenJS.NodeJS.LTS` | `brew install node@22` | `nvm install 22` (or `apt install nodejs` ≥18) |
| Python | 3.11 | `winget install Python.Python.3.11` | `brew install python@3.11` | `sudo apt install python3.11 python3.11-venv` |
| make | any | use WSL2 (`wsl --install`) or the raw commands below | preinstalled (Xcode CLT) | `sudo apt install make` |
| Git | any | `winget install Git.Git` | `brew install git` | `sudo apt install git` |

**No Java is required** — local emulator runs use [`fireemu`](https://www.npmjs.com/package/fireemu)
(a Node-based Firestore/Auth emulator runner; the official Firebase emulator is used in CI).

```bash
git clone https://github.com/sanket-0007/Nuavantra-Tech-Agency-manager.git
cd Nuavantra-Tech-Agency-manager
```

Without `make`, every target below has a raw equivalent (`make <target>` is just a shortcut).

## 2. Firebase projects (once, per environment)

Create **two** Firebase projects: `nuavantra-dev` (development) and `nuavantra-prod`
(production). For each:

1. **Authentication → Sign-in method → Email/Password** → enable.
2. **Firestore Database → Create database** (production mode; rules deploy from `/firebase`).
3. **Project settings → Your apps → Web app (</>)** → register → copy the config values
   (these become the `VITE_FIREBASE_*` env vars).
4. **Project settings → Service accounts → Generate new private key** — backend only, never
   commit it. Prefer `FIREBASE_SERVICE_ACCOUNT_JSON_BASE64` (base64 of the file) in env vars.
5. **App Check**: enable reCAPTCHA Enterprise for the web app; enforcement steps are in
   [`SECURITY.md`](SECURITY.md) (off by default via `APP_CHECK_ENFORCED=false`).
6. Restrict the web API key (HTTP referrer) and **Authentication → Settings → Authorized
   domains** to your real domains.

## 3. Local setup

```bash
make setup            # installs backend (venv + requirements) and frontend (npm) deps
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
# fill in the Firebase values, or leave them for emulator mode (below)
```

Raw commands (no make):

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.txt
cd frontend && npm install && cd ..
```

### 3a. With emulators (no real Firebase project needed)

```bash
# one terminal: Auth + Firestore emulators via fireemu (no Java)
cd frontend && npx fireemu exec --firebase-json ../firebase/firebase.json \
  --project nuavantra-test --only auth,firestore -- sleep infinity

# backend/.env:                USE_FIREBASE_EMULATORS=true
# frontend/.env.local:         VITE_USE_FIREBASE_EMULATORS=true
make dev                       # backend :8000 + frontend :5173
```

`make test-rules`, `make test-integration` and `make test-e2e` start the emulators
themselves — you don't need a separate emulator terminal for tests.

### 3b. Without emulators (real dev project)

Set `USE_FIREBASE_EMULATORS=false` + the service account in `backend/.env`, and the matching
`VITE_FIREBASE_*` values in `frontend/.env.local`, then `make dev`.

### First super admin (local script — there is NO API for this)

```bash
# 1. sign up normally at http://localhost:5173/signup and verify the email
#    (creates the Firebase Auth user)
# 2. promote it:
cd backend
.venv/bin/python scripts/create_superadmin.py --email you@nuavantra.tech \
  --create-with-password 'YourStrongPassw0rd!' --enroll-totp
#    --create-with-password  creates the Auth user if it doesn't exist (emulator/local)
#    --enroll-totp           prints the TOTP secret once (SECRET=…) and clears
#                            mfaVerifiedAt so the first login exercises the 2FA gate
#    --demote-existing       also strips superAdmin from other users (prod rotation)
# 3. sign in at /nuavantra-admin/login and complete TOTP 2FA (mandatory)
```

### Database migrations

```bash
cd backend
.venv/bin/python migrations/runner.py --status     # applied / pending
.venv/bin/python migrations/runner.py --dry-run    # plan only
.venv/bin/python migrations/runner.py              # apply (refuses APP_ENV=production)
```

## 4. Tests (every suite)

| Suite | Command | Needs emulator? | Runs in CI? |
|---|---|---|---|
| Backend lint + types | `make lint` (ruff, mypy) | no | yes |
| Frontend lint + types | `make lint` (eslint, tsc) | no | yes |
| Backend unit/API | `make test` (pytest) | no | yes |
| Frontend unit | `make test` (vitest) | no | yes |
| Firestore rules | `make test-rules` (vitest + fireemu **locally**; official Firebase emulator in CI) | yes | yes |
| Repository integration | `make test-integration` (pytest −m integration + fireemu) | yes | yes |
| Playwright e2e | `make test-e2e` (or `ARGS=e2e/03-client-task.spec.ts make test-e2e`) | yes (started by `e2e/run.sh`) | no (local only) |
| Dependency audits | `pip-audit -r backend/requirements.txt --no-deps`, `npm audit` | no | yes (npm/pip audit + Gitleaks) |

Playwright details: `frontend/e2e/run.sh` boots Auth+Firestore emulators (fireemu), the
backend (uvicorn :8000) and Vite in e2e mode (:5173), bootstraps the super admin, then runs
`npx playwright test`. Desktop Chromium (sparticuz build) + a Pixel 7 mobile project.
Current results for every suite: [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md).

## 5. Environment variables

**Backend — `backend/.env.example` (copy to `backend/.env`):**

| Variable | Default | Purpose |
|---|---|---|
| `APP_ENV` | `development` | `development` \| `test` \| `production` (production tightens errors/caching) |
| `FIREBASE_PROJECT_ID` | `nuavantra-dev` | Firebase project the backend talks to |
| `FIREBASE_SERVICE_ACCOUNT_JSON_BASE64` | — | base64 of the service-account JSON (preferred) |
| `GOOGLE_APPLICATION_CREDENTIALS` | — | absolute path to the service-account JSON (alternative) |
| `USE_FIREBASE_EMULATORS` | `false` | point Admin SDK at local Auth/Firestore emulators |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | CORS allowlist, comma-separated |
| `APP_CHECK_ENFORCED` | `false` | enforce Firebase App Check (`X-Firebase-AppCheck`) |
| `MFA_ENCRYPTION_KEY` | — | Fernet key for TOTP secrets at rest (required in prod) |
| `RATE_LIMIT_AUTH_PER_MINUTE` | `10` | auth endpoints per IP per minute |
| `RATE_LIMIT_API_PER_MINUTE` | `120` | general API per IP per minute |
| `RATE_LIMIT_CSV_PER_MINUTE` | `6` | CSV import per IP per minute |
| `RATE_LIMIT_EXPORT_PER_MINUTE` | `10` | data export per IP per minute |
| `LOG_LEVEL` | `INFO` | uvicorn/app log level |
| `DOCS_ENABLED` | `true` | serve `/docs` + `/openapi.json` — **set `false` in production** (404s; covered by `test_docs_disabled_flag_respected`) |
| `MAX_REQUEST_BYTES` | `1000000` | request body cap (API) |
| `MAX_CSV_IMPORT_BYTES` | `2000000` | CSV import cap (brief §17.2) |

**Frontend — `frontend/.env.example` (copy to `frontend/.env.local`):**

| Variable | Purpose |
|---|---|
| `VITE_FIREBASE_API_KEY` | web API key from the Firebase web app |
| `VITE_FIREBASE_AUTH_DOMAIN` | e.g. `nuavantra-dev.firebaseapp.com` |
| `VITE_FIREBASE_PROJECT_ID` | Firebase project id |
| `VITE_FIREBASE_STORAGE_BUCKET` | e.g. `nuavantra-dev.appspot.com` |
| `VITE_FIREBASE_MESSAGING_SENDER_ID` | sender id from the web app config |
| `VITE_FIREBASE_APP_ID` | web app id |
| `VITE_RECAPTCHA_V3_SITE_KEY` | App Check reCAPTCHA site key (optional until enforcement) |
| `VITE_API_BASE_URL` | backend base URL, e.g. `http://localhost:8000/api/v1` |
| `VITE_USE_FIREBASE_EMULATORS` | `true` → web SDK talks to local emulators only |

`frontend/.env.e2e` (gitignored, auto-created by `e2e/run.sh`) carries dummy emulator values
for the Playwright run. **Never commit real `.env` files or service-account JSON** — both are
git-ignored and CI runs Gitleaks.

## 6. OpenAPI docs

- Dev: `http://localhost:8000/docs` (Swagger UI) and `/openapi.json`.
- Production: set `DOCS_ENABLED=false` → both routes return **404** (verified by
  `backend/tests/test_security.py::test_docs_disabled_flag_respected`).

## 7. Deployment (never without explicit approval)

| Layer | Where | Steps |
|---|---|---|
| Frontend | **Vercel** | Import repo → framework **Vite** → root **`frontend/`** → build `npm run build` → output `dist`. Add every `VITE_*` var from §5 (prod project). `frontend/vercel.json` already sets SPA rewrites + security headers + CSP. |
| Backend | **Render** | New **Web Service** → root `backend/` → runtime Docker or build `pip install -r requirements.txt` → start `uvicorn app.main:app --host 0.0.0.0 --port $PORT` → health check `/api/v1/health`. Add every backend var from §5 with `APP_ENV=production`, `DOCS_ENABLED=false`, prod `ALLOWED_ORIGINS`. |
| Database | **Firebase** | `firebase deploy --only firestore:rules,firestore:indexes --project nuavantra-prod` (indexes: 37 composite indexes in `firebase/firestore.indexes.json`). Enable App Check enforcement per `SECURITY.md`. |
| DNS / WAF | **Cloudflare** | Point the apex + `www` at Vercel, `api.` at Render → SSL mode **Full (strict)** → managed WAF + bot protection + rate limiting rules. |

**Free-plan limits & behavior (be aware before going live):**

- **Render free web services sleep** after ~15 minutes without traffic; the first request
  after idle takes ~30–60 s (cold start) and the frontend retries with a friendly loading
  state. Upgrade or keep-alive pings if that's unacceptable.
- **Render free**: 512 MB RAM, ephemeral disk (fine — all state lives in Firestore).
- **Vercel Hobby**: fine for personal/eval use; check the current terms for commercial use.
- **Firebase Spark (free)**: 50 K reads / 20 K writes per day — the Super Admin dashboard's
  free-plan usage indicators warn near those thresholds (`freePlanLimits` in
  `/platform/dashboard`).
- Keep **dev and prod fully separate**: two Firebase projects, two `.env` sets, two Vercel/
  Render environments.

## 8. Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — structure, request flow, data model, API map
- [`docs/PERMISSIONS.md`](docs/PERMISSIONS.md) — final role/permission matrix
- [`docs/TEST_RESULTS.md`](docs/TEST_RESULTS.md) — every suite, numbers, where each ran
- [`docs/PRE_LAUNCH_CHECKLIST.md`](docs/PRE_LAUNCH_CHECKLIST.md) — go-live checklist
- [`docs/BACKUP_RESTORE.md`](docs/BACKUP_RESTORE.md) — backup/restore procedure
- [`SECURITY.md`](SECURITY.md) — threat model, OWASP/§14 PASS table, pre-production
  checklist, incident response runbook

## Feature surface (Phases 1–5)

- **Auth & tenancy** — email/password + verification, invites (single-use, 7-day expiry,
  hashed at rest), roles (superAdmin / agencyAdmin / employee), server-side permission gates,
  tenant isolation on every endpoint, TOTP 2FA for the Super Admin.
- **Agency workspace** — clients (CRUD, soft delete/restore, brand kits), services catalogue,
  Kanban board (custom statuses, drag & drop desktop / swipe mobile), task comments,
  checklists, revision history, templates, recurring tasks, bulk assign.
- **Team** — employees with per-person permission toggles (server-enforced), live presence
  board (realtime), notifications inbox (realtime), 24 h edit window for own entries.
- **Approvals** — log what went to clients, feedback states, turnaround stats, reminders;
  approved → linked task auto-moves and the assignee is notified.
- **Metrics** — manual + CSV import (preview, validation, undo, formula-injection guards),
  server-calculated CTR/CPC/CPM/CPL/ROAS, charts, CSV export.
- **Finance & export** — draft invoices, full data export (JSON/CSV) behind password re-auth.
- **Super Admin panel** — dashboard (counts, signups/week, free-plan usage warnings), agency
  approve/suspend/reactivate/limits/notes/soft-delete (suspension blocks that agency
  immediately), users list with disable, platform settings (manual approval, signups,
  maintenance banner, default services/templates), platform-wide announcements shown in every
  agency dashboard, platform audit log — counts/metadata only, never agency client content.
- **Mobile** — employee bottom tab bar, 56 px touch targets, safe-area aware; every critical
  flow works on a phone (Playwright Pixel 7 project).

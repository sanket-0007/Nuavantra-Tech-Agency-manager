# Nuavantra Tech

**Nuavantra Tech** is a multi-tenant SaaS platform where any digital marketing agency owner can
create an account and run their entire agency from one place — clients, tasks, approvals, team
workload and campaign performance. Nuavantra Tech (the platform company) gets a Super Admin panel
to manage all signed-up agencies.

> **Status: Phase 1 complete** (monorepo, CI, auth, RBAC, tenant isolation, Firestore rules,
> landing page, super-admin bootstrap). Later phases are tracked in the project brief §17.

## Repository layout

```
/frontend   React + TypeScript + Vite + Tailwind + shadcn-style UI (PWA, TanStack Query)
/backend    Python 3.11 + FastAPI + Pydantic v2 + Firebase Admin SDK (REST /api/v1)
/firebase   firestore.rules, firestore.indexes.json, firebase.json (emulator config)
/.github    CI workflow (lint, type-check, tests, audits, secret scan, build)
/docs       ARCHITECTURE.md, PERMISSIONS.md, SECURITY.md (repo root)
```

## Prerequisites

- **Node.js 22+** and npm
- **Python 3.11+**
- **Java 21** (only for the local Firestore emulator / rules tests)
- **Firebase CLI** (`npm i -g firebase-tools`)
- Two Firebase projects: `nuavantra-dev` and `nuavantra-prod`

## 1. Create the Firebase projects (once)

1. Create project **`nuavantra-dev`** (and later `nuavantra-prod`).
2. **Authentication → Sign-in method → Email/Password** → enable.
3. **Firestore Database** → create (production mode — rules are deployed from `/firebase`).
4. **Project settings → Your apps → Web app (</>)** → register an app → copy the config values.
5. **Project settings → Service accounts → Generate new private key** — this JSON is for the
   backend only. **Never commit it.** Prefer `FIREBASE_SERVICE_ACCOUNT_JSON_BASE64` (base64 of
   the file) in environment variables.
6. **App Check**: enable reCAPTCHA Enterprise for the web app, then enforce App Check on Auth and
   Firestore once the site is live (see SECURITY.md).
7. Restrict the web API key (HTTP referrer) and **Authentication → Settings → Authorized domains**
   to your real domains.

## 2. Local development (one command setup)

```bash
make setup          # installs backend + frontend dependencies
cp backend/.env.example backend/.env      # fill in Firebase values (or use emulators)
cp frontend/.env.example frontend/.env.local
```

### With emulators (no real Firebase project needed for UI work)

```bash
firebase emulators:start --only auth,firestore --project nuavantra-dev   # needs Java
# backend/.env  → USE_FIREBASE_EMULATORS=true
# frontend/.env.local → VITE_USE_FIREBASE_EMULATORS=true
make dev           # runs backend (8000) + frontend (5173) together
```

### Without emulators (real dev project)

Set `USE_FIREBASE_EMULATORS=false` + service account in `backend/.env`, and the matching
`VITE_FIREBASE_*` values in `frontend/.env.local`.

### First super admin (local script — there is NO API for this)

```bash
# 1. sign up normally at /signup and verify the email (creates the Firebase user)
cd backend && python scripts/create_superadmin.py --email you@nuavantra.tech
# 2. sign in at /nuavantra-admin/login and complete TOTP 2FA (mandatory)
```

### Database migrations

```bash
cd backend
python migrations/runner.py --status      # show applied/pending
python migrations/runner.py --dry-run     # plan only
python migrations/runner.py               # apply (refuses APP_ENV=production)
```

## 3. Tests

```bash
make lint               # ruff + mypy + eslint + tsc
make test               # backend unit/API + frontend unit (no emulator needed)
make test-rules         # Firestore RULES tests on a real emulator (fireemu — no Java)
make test-integration   # repository integration tests on the same emulator
```

```bash
make test           # backend (pytest) + frontend (vitest)
make lint           # ruff + mypy (backend), eslint + tsc (frontend)

# Firestore security-rules tests (needs Java + firebase-tools):
cd frontend && npm run test:rules
```

CI (`.github/workflows/ci.yml`) runs lint, type-check, unit/API tests, the rules tests,
`npm audit`, `pip-audit` and a Gitleaks secret scan on every pull request.

### Phase 2 feature surface

- **Clients** — CRUD, status, search, brand kits, soft delete + restore
- **Services** — catalogue with default rates
- **Tasks & Kanban** — drag & drop (desktop) / swipeable columns (mobile),
  custom statuses, assign + bulk-assign, comments, checklists, revision
  history, optimistic versioning, templates, recurring tasks
- **Employees** — workload meters + per-person permission toggles (server-enforced)
- **Presence** — start/pause/stop; owner's live team board (realtime listener, rules path 1)
- **Notifications** — recipient inbox + unread badge; assignment/comment triggers (realtime, rules path 2)
- **Mobile** — employee bottom tab bar, 56px touch targets, safe-area aware

### Phase 3 feature surface

- **Approvals tracker** — log what went to clients (date + channel), record
  Approved / Changes Requested / No response with feedback, days-waiting and
  turnaround stats, one-click copy-reminder; **on Client Approved the linked
  task auto-moves to "Approved - Ready to Finalize" and the assignee is
  notified**. Owner-only (`approvals:read` / `approvals:write`).
- **Performance metrics** — manual entry + CSV import for ad / web / SEO /
  social rows; server-calculated CTR, CPC, CPM, CPL, ROAS; trend, month-over-
  month and platform-comparison charts; CSV export. CSV import: column mapping,
  dry-run preview, line-by-line validation, 2 MB / 1 000-row caps, row-hash
  duplicate protection, per-import batch undo, formula-injection guards on both
  import and export. Employees are scoped to `assignedClientIds`.
  Pluggable connector interface (`app/services/connectors.py`) — no paid APIs.
- **Live Links** — per client: Meta Ads, Google Ads, GA4, Search Console,
  PageSpeed, socials, Drive / Canva / Figma. Server-enforced https-only
  (`javascript:` / `data:` / http / credentials rejected), "Open Live Data"
  buttons open with `rel="noopener noreferrer"`.
- **Daily reports** — employees create/edit their own (one per day); owner
  reviews with a comment and the author gets a notification.
- **Time entries** — employees log and edit their own hours (≤ 24/day),
  owners see the team's entries + totals.
- **Employee mobile screens** — Reports and Metrics tabs in the bottom bar;
  phone-size forms, CSV import usable on mobile (file picker → preview →
  commit → undo).

## 4. Deployment (never without explicit approval)

| Layer    | Where          | Notes                                                                 |
|----------|----------------|-----------------------------------------------------------------------|
| Frontend | **Vercel**     | `frontend/` — SPA rewrites + security headers in `vercel.json`        |
| Backend  | **Render**     | `backend/` — `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (web service, `/api/v1/health` health check) |
| Database | **Firebase**   | `firebase deploy --only firestore:rules,firestore:indexes --project <env>` |
| DNS/WAF  | **Cloudflare** | SSL (Full strict), managed WAF, bot protection, rate limiting         |

- Use **separate env vars** for dev and prod (two Firebase projects, two `.env` files).
- Free-tier Render instances sleep — the frontend shows a friendly loading state and retries.
- OpenAPI docs (`/docs`) are disabled automatically when `APP_ENV=production` (`DOCS_ENABLED=false`).

## 5. Environment variables

- Backend: `backend/.env.example` (Firebase project, service account, allowed origins,
  MFA encryption key, rate limits, log level)
- Frontend: `frontend/.env.example` (`VITE_FIREBASE_*`, `VITE_API_BASE_URL`,
  `VITE_RECAPTCHA_V3_SITE_KEY`, `VITE_USE_FIREBASE_EMULATORS`)

**Never commit real `.env` files or service-account JSON** — both are git-ignored, and CI runs
Gitleaks to catch accidental leaks.

## Documentation

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — structure, request flow, data model, API map
- [`docs/PERMISSIONS.md`](docs/PERMISSIONS.md) — role/permission matrix
- [`SECURITY.md`](SECURITY.md) — threat model, pre-production checklist, incident runbook

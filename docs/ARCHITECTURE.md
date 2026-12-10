# Nuavantra Tech — Architecture (short)

Multi-tenant SaaS for digital marketing agencies. Platform company: **Nuavantra Tech**.
Full spec lives in the project brief; this file is the Phase 1 orientation doc (max 2 pages).

## 1. Folder structure

```
/ (monorepo)
├── frontend/            React 18 + TypeScript + Vite + Tailwind + shadcn-style UI
│   └── src/
│       ├── app/         router, providers, layout
│       ├── features/    landing, auth, admin, employee, superadmin
│       ├── components/  ui/ (design system), shared
│       ├── lib/         firebase.ts, api client, utils, types
│       ├── hooks/       auth, idle-logout, media
│       └── tests/       vitest specs
├── backend/             Python 3.11 + FastAPI + Pydantic v2
│   └── app/
│       ├── main.py      app factory, middleware, router mount
│       ├── core/        config, logging, errors, security (ID-token verify), rate limit, deps (RBAC)
│       ├── models/      Pydantic schemas (extra="forbid", strict)
│       ├── repositories/ one module per Firestore collection (Admin SDK only)
│       ├── services/    business logic (auth, invites, claims, MFA, audit)
│       ├── api/v1/      routers (auth, invites, agencies, employees, platform, health)
│       ├── migrations/  versioned idempotent scripts + schema_meta/version
│       └── scripts/     create_superadmin.py (bootstrap; no API can create superAdmin)
├── firebase/            firestore.rules, firestore.indexes.json, firebase.json (emulator config)
├── .github/workflows/   ci.yml (lint, typecheck, tests, audits, secret scan, build)
├── docs/                ARCHITECTURE.md, SECURITY.md, permissions matrix
└── README.md            setup runbook
```

## 2. Request flow

```
Browser (React PWA)
   │  1. email/password sign-in  →  Firebase Auth (web SDK, login only)
   │  2. receives Firebase ID token (in-memory; Firebase persists its own session)
   │  3. HTTPS  Authorization: Bearer <ID token>
   ▼
FastAPI (/api/v1)  ── verifies token EVERY request (signature, expiry, audience,
   │                 email_verified, revocation for sensitive actions)
   │  ── reads role + agencyId from verified custom claims (set only by backend)
   │  ── require_role / require_permission dependencies (deny by default)
   │  ── tenant isolation: agency_id comes ONLY from token, passed explicitly
   ▼
Firebase Admin SDK  →  Cloud Firestore (agencies/{agencyId}/... scoped queries)
Firestore Security Rules  →  deny-all except 2 read-only realtime paths:
      • agencies/{aid}/presence/{uid}   read, token.agencyId==aid && role==agencyAdmin
      • agencies/{aid}/notifications/*  read, token agencyId==aid && recipientId==uid
```

The browser never writes Firestore. Realtime `onSnapshot` is used only for those two
read-only paths (live team board, notifications). No Cloud Functions, no Storage
(attachments are validated https links), no paid services.

## 3. Firestore collections

Top level: `users/{uid}` · `agencies/{agencyId}` · `invites/{sha256(token)}` ·
`platformSettings/global` · `platformAnnouncements/{id}` · `platformAuditLogs/{id}` ·
`platformUsage/{yyyy-MM-dd}` · `schema_meta/version`

Under `agencies/{agencyId}/` (tenant root — everything else lives here):
`clients` · `serviceCatalog` · `clientServices` · `tasks` (+ sub: `comments`, `versions`) ·
`approvals` · `adMetrics` · `webMetrics` · `seoMetrics` · `socialMetrics` · `liveLinks` ·
`dailyReports` · `timeEntries` · `presence/{uid}` · `notifications` · `meetingNotes` ·
`invoices` · `customStatuses` · `settings/general` · `stats/current` · `importBatches` ·
`activityLogs` (append-only) · `usage/{yyyy-MM-dd}`

Every doc: server-generated id, `agencyId`, `createdBy`, `createdAt`/`updatedAt`
(server timestamps), `schemaVersion`; soft delete (`isDeleted`, `deletedAt`) for
clients, tasks, invoices. Stats rollups updated in the same transaction as the change.

## 4. API routes (`/api/v1`, JSON, Pydantic-validated)

- **health** `GET /health`
- **auth** `POST /auth/register-agency` · `POST /auth/accept-invite` · `GET /auth/me` ·
  `POST /auth/logout-event` · `POST /auth/mfa/setup` · `POST /auth/mfa/verify` ·
  `POST /auth/mfa/challenge` · `POST /auth/change-password` (re-auth)
- **invites** `POST /invites` · `GET /invites` · `DELETE /invites/{inviteId}`
- **employees** `GET /employees` · `GET /employees/{uid}` · `PATCH /employees/{uid}` (role/permissions/status)
- **agencies** `GET /agencies/me` · `PATCH /agencies/me`
- **platform** (superAdmin only) `GET /platform/agencies` · `GET /platform/agencies/{id}` ·
  `POST /platform/agencies/{id}/approve|suspend|reactivate` · `GET /platform/usage`
- later phases add: clients, services, tasks, approvals, metrics, presence, dailyReports,
  timeEntries, reports, finance, notifications, stats, settings (see brief §8).

Standard error envelope: `{"error": {"code", "message", "details"}}` · request ids in logs ·
OpenAPI auto-generated (protected in production).

## 5. Environments

`nuavantra-dev` / `nuavantra-prod` Firebase projects, separate `.env` files
(frontend `VITE_*`, backend secrets), emulators for local dev, Vercel (frontend) +
Render (backend) + Cloudflare (DNS/WAF). Never deploy without explicit approval.

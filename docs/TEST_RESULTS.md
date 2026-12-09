# Nuavantra Tech — Test Results Report

_Last run: 2026-12-09, branch `arena/659b6c21-nuavantra-tech-agency-manager`, commit `66316f4`.
All numbers below are from that run unless noted._

## Summary

| # | Suite | Command | Result | Where it ran |
|---|---|---|---|---|
| 1 | Backend lint (ruff) | `cd backend && .venv/bin/ruff check app tests scripts migrations` | **pass** (0 findings) | local |
| 2 | Backend types (mypy) | `cd backend && .venv/bin/mypy app` | **pass** (84 files) | local |
| 3 | Backend unit/API (pytest) | `cd backend && .venv/bin/pytest -q` | **256 passed, 49 skipped** (skips = integration-marked, see #5) | local |
| 4 | Frontend types (tsc) | `cd frontend && npx tsc --noEmit` | **pass** (0 errors; includes `e2e/` + `playwright.config.ts`) | local |
| 5 | Frontend lint (eslint) | `cd frontend && npx eslint .` | **pass** (0 errors) | local |
| 6 | Repository integration | `make test-integration` (pytest `-m integration` on **fireemu** Firestore emulator) | **49 passed** | local (fireemu) |
| 7 | Firestore security rules | `make test-rules` (vitest + fireemu) | **38 passed** | local (fireemu) |
| 8 | Firestore security rules (CI) | `firestore-rules` job in `.github/workflows/ci.yml` | runs on the **official Firebase emulator** | GitHub Actions |
| 9 | Frontend unit (vitest) | `cd frontend && npx vitest run` | **133 passed** (21 files) | local |
| 10 | Production build | `cd frontend && npm run build` | **pass** (PWA precache 90 entries) | local |
| 11 | Playwright e2e (full) | `make test-e2e` (`frontend/e2e/run.sh`) | **8/8 passed — 2.1 min** | local (fireemu auth+firestore, uvicorn :8000, Vite :5173, sparticuz Chromium + Pixel 7) |
| 12 | pip-audit | `pip-audit -r backend/requirements.txt --no-deps` | **0 known vulnerabilities** | local |
| 13 | npm audit | `npm audit` | **0 vulnerabilities** | local |
| 14 | Secret scan | Gitleaks job in CI | runs on every push/PR | GitHub Actions |
| 15 | OpenAPI docs gate | `test_docs_disabled_flag_respected` (part of #3) | `/docs` + `/openapi.json` return **404** when `DOCS_ENABLED=false` | local |

## Playwright e2e — per spec (local, all green)

| Spec | Covers | Time |
|---|---|---|
| `01-owner-signup.spec.ts` | owner signup → emulator email verification → register-agency → session survives reload → logout → re-login | 12.1 s |
| `02-invite-join.spec.ts` | owner creates invite → employee joins via `/join/` (2nd context) → verify → accept → `/employee` | 15.4 s |
| `03-client-task.spec.ts` | create client → create task → open card → move status on the Kanban board | 12.9 s |
| `04-admin-work.spec.ts` | approval quick-log → CSV metrics import + undo → finance invoice | 13.2 s |
| `05-export-reauth.spec.ts` | data export behind password re-auth → downloaded JSON parses | 9.6 s |
| `06-superadmin.spec.ts` | super admin TOTP gate → manual-approval setting → approve/suspend (suspended owner sees “workspace is paused”) → platform announcement → PDF (`%PDF-` + >5 KB) | 23.6 s |
| `07-presence-notifications.spec.ts` | employee checks in → owner’s live team board updates (realtime) → task assignment → employee’s bell shows the unread notification | 22.8 s |
| `08-mobile.spec.ts` (Pixel 7 project) | employee bottom tab bar → Kanban swipe → presence | 13.6 s |

## Real bugs these tests caught (all fixed)

1. **Aggregation shape** — `collection_group().count().get()` returns nested results in
   google-cloud-firestore 2.x; `/platform/dashboard` 500’d on the real client (fakes masked
   it). Fixed + integration regression test.
2. **Settings defaults never persisted** — the first `PATCH /platform/settings` created the
   settings doc without `defaultServices`/`defaultTemplates`; the settings page crashed
   (`values.join` on `undefined`). `get_settings()` now initializes/backfills + regression
   test.
3. **Presence freshness compared wrong formats** — `str(datetime)` (space) vs `isoformat()`
   (T) made the owner’s team board always show “idle”. Now `_iso()` on both sides.
4. **Assignment notifications skipped** — the task dialog assigns via `PATCH /tasks/{id}` and
   bulk-assign never created notifications (only `POST /assign` did). Both now notify the
   new assignee.
5. **Invited employee display name dropped** — invites carried no name and the join-form name
   was discarded, so boards showed raw emails. Invite panel now collects the name, the join
   form persists it across email verification, and `accept-invite` accepts `displayName`.
6. **Session token staleness after provisioning** — after register-agency/accept-invite the
   frontend now force-refreshes the ID token (was landing on “Complete your agency setup”).
7. **Super admin MFA gate skipped** — bootstrap enrollment used to leave `mfaVerifiedAt`
   fresh; the script now clears it so the first login exercises the TOTP gate.
8. **Test-harness issues** — e2e now type-checked by `tsc` (caught a missing import) and
   uses unique per-spec emails (a process-constant email collided across specs in one run).

## Known non-blocking noise

- fireemu logs a Firestore **deny** for `agencies/{id}/notifications/fireemu-placeholder`
  (unauthenticated SDK placeholder write) — the rules correctly reject it; no app impact.
- Backend bare `pytest` skips the 49 integration-marked tests by design; run
  `make test-integration` for those (result above: 49/49).

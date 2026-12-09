# Nuavantra Tech — Permissions Matrix

Enforced by `backend/app/core/permissions.py` (`require_role` / `require_permission`) and covered
by automated tests for every endpoint. **Deny by default**: anything not listed is denied.

## Roles

| Role | Scope | How obtained |
|---|---|---|
| `superAdmin` | Platform metadata, agencies, usage, settings, audit | `backend/scripts/create_superadmin.py` only (no API can create/promote one) |
| `agencyAdmin` | Full control inside **own agency only** | Owner signup (`POST /auth/register-agency`) |
| `employee` | Only what the owner permits (own records + assigned data) | Invite acceptance (`POST /auth/accept-invite`) |
| `client` | Read-only portal + approve/request-changes | Phase 6 (optional) |

## Permission matrix (Phase 1 endpoints)

| Permission | superAdmin | agencyAdmin | employee (defaults) |
|---|:-:|:-:|:-:|
| `platform:manage` (agencies list/detail/approve/suspend, settings, usage, audit) | ✅ (+ fresh TOTP required) | ❌ | ❌ |
| `agency:read` (GET /agencies/me, /auth/me) | — | ✅ | ✅ |
| `settings:write` (PATCH /agencies/me — profile/logo/custom statuses; deletion request) | ❌ | ✅ | ❌ |
| `agency:update` (task board status config) | ❌ | ✅ | ❌ |
| `employees:read` (list/get teammates) | ❌ | ✅ | ✅ |
| `employees:invite` (create/list/revoke invites) | ❌ | ✅ | ❌* |
| `employees:update` (role/permissions/status changes) | ❌ | ✅ (owner only) | ❌ |

\* Employees can be granted any agency permission (except `platform:manage`) via per-employee
toggles stored on `users/{uid}.permissions` — `{"employees:invite": true}` grants it, `false`
revokes it. Effective set = employee defaults ⊕ owner toggles.

## Reserved / hard rules

- **`platform:manage` is never grantable to employees** (filtered out of toggles).
- Role and `agencyId` are **immutable to the user** — only the backend writes them (claims set in
  register/invite/employee-update flows only).
- Only an `agencyAdmin` can change employee roles, and **never their own** (`CANNOT_CHANGE_OWN_ROLE`).
- Role/status changes update claims **and revoke refresh tokens**; stale tokens are rejected by the
  claims⇄profile consistency check on the very next request.
- superAdmin TOTP: `/auth/mfa/*` setup/challenge is allowed pre-enrollment; every `/platform/*`
  request requires a TOTP verification newer than 10 minutes (`MFA_REQUIRED` otherwise).
- Suspension of an agency blocks all its members on the next request (status re-checked with no
  cache in production) and revokes member sessions.

## Shipped gates (Phases 2–4)

| Area | Enforced rule |
|---|---|
| Finance / invoices | `finance:read` / `finance:write` — admin by default, employee opt-in via owner toggle |
| Reports | `reports:read` (monthly/weekly); plan writes need `clients:write` + rate limit |
| Audit log viewer | `GET /activity-logs` — `agencyAdmin` role only (employees never see the trail) |
| Data export | `POST /export/agency` (agencyAdmin) / `POST /export/self` (own data) — both require a credential &lt; 15 min old (`auth_time`), 10/hour, audited |
| Settings | `settings:write` for agency profile/statuses/deletion request (3/hour); notification prefs are own-user only |
| Daily reports | Employee writes/edits own; admin reads and reviews all in agency |
| Presence | Employee writes own state via API; **owner reads** via the rules-allowed realtime path |
| Notifications | Recipient-only realtime read (enforced by rules) |

## Still planned

| Area | Planned rule (brief §5/§10/§11) |
|---|---|
| Clients / metrics | `canCreateClients`, `canViewAdSpend` per-employee toggles |
| Client portal | Phase 6 (optional) read-only + approve/request-changes |

Every new endpoint must (1) take `agency_id` from the verified token, (2) declare a
`require_permission(...)`, and (3) ship with a permission-denied test.

"""Central permission matrix (roles → permissions). Enforced by require_permission."""

from __future__ import annotations

from enum import StrEnum


class Permission(StrEnum):
    AGENCY_READ = "agency:read"
    AGENCY_UPDATE = "agency:update"
    EMPLOYEES_READ = "employees:read"
    EMPLOYEES_INVITE = "employees:invite"
    EMPLOYEES_UPDATE = "employees:update"
    CLIENTS_READ = "clients:read"
    CLIENTS_WRITE = "clients:write"
    SERVICES_READ = "services:read"
    SERVICES_WRITE = "services:write"
    TASKS_READ = "tasks:read"
    TASKS_WRITE = "tasks:write"
    APPROVALS_READ = "approvals:read"
    APPROVALS_WRITE = "approvals:write"
    METRICS_READ = "metrics:read"
    METRICS_WRITE = "metrics:write"
    AD_SPEND_READ = "adSpend:read"
    DAILY_REPORTS_READ = "dailyReports:read"
    DAILY_REPORTS_WRITE = "dailyReports:write"
    TIME_ENTRIES_WRITE = "timeEntries:write"
    FINANCE_READ = "finance:read"
    FINANCE_WRITE = "finance:write"
    REPORTS_READ = "reports:read"
    SETTINGS_WRITE = "settings:write"
    NOTIFICATIONS_READ = "notifications:read"
    PRESENCE_READ = "presence:read"
    PLATFORM_MANAGE = "platform:manage"


# Every permission an agencyAdmin holds inside their own agency.
AGENCY_ADMIN_PERMISSIONS: frozenset[Permission] = frozenset(
    p for p in Permission if p != Permission.PLATFORM_MANAGE
)

# Defaults for employees (per brief §5/§11). Owners may toggle these per
# employee. Ad spend (`adSpend:read`) and client creation (`clients:write`)
# and finance (`finance:read`) are deliberate opt-ins — not in this set.
EMPLOYEE_DEFAULT_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.AGENCY_READ,
        Permission.EMPLOYEES_READ,
        Permission.CLIENTS_READ,
        Permission.SERVICES_READ,
        Permission.TASKS_READ,
        Permission.TASKS_WRITE,
        Permission.METRICS_READ,
        Permission.METRICS_WRITE,
        Permission.DAILY_REPORTS_READ,
        Permission.DAILY_REPORTS_WRITE,
        Permission.TIME_ENTRIES_WRITE,
        Permission.REPORTS_READ,
        Permission.NOTIFICATIONS_READ,
    }
)


def effective_permissions(role: str | None, employee_overrides: dict[str, bool] | None) -> frozenset[Permission]:
    """Resolve the permission set for a role plus per-employee toggles.

    - agencyAdmin: everything inside the agency (never PLATFORM_MANAGE).
    - superAdmin: platform-only; agency permissions are not granted (privacy rule).
    - employee: defaults, with owner toggles able to add/remove agency permissions.
    """
    if role == "agencyAdmin":
        return AGENCY_ADMIN_PERMISSIONS
    if role == "superAdmin":
        return frozenset({Permission.PLATFORM_MANAGE})
    if role == "employee":
        perms = set(EMPLOYEE_DEFAULT_PERMISSIONS)
        for key, enabled in (employee_overrides or {}).items():
            try:
                perm = Permission(key)
            except ValueError:
                continue
            if perm == Permission.PLATFORM_MANAGE:
                continue  # never grantable to employees
            if enabled:
                perms.add(perm)
            else:
                perms.discard(perm)
        return frozenset(perms)
    return frozenset()

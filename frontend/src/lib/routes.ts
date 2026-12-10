/** Role → home route mapping (pure, unit tested). */
import type { Role } from "./types";

export const ROUTES = {
  landing: "/",
  signup: "/signup",
  adminLogin: "/admin-login",
  employeeLogin: "/employee-login",
  superAdminLogin: "/nuavantra-admin/login",
  verifyEmail: "/verify-email",
  forgotPassword: "/forgot-password",
  join: "/join",
  admin: "/admin",
  adminClients: "/admin/clients",
  adminServices: "/admin/services",
  adminTasks: "/admin/tasks",
  adminEmployees: "/admin/employees",
  adminApprovals: "/admin/approvals",
  adminMetrics: "/admin/metrics",
  adminReports: "/admin/reports",
  adminFinance: "/admin/finance",
  adminAudit: "/admin/audit",
  adminSettings: "/admin/settings",
  employee: "/employee",
  employeeClients: "/employee/clients",
  employeeTasks: "/employee/tasks",
  employeeReports: "/employee/reports",
  employeeMetrics: "/employee/metrics",
  superAdmin: "/nuavantra-admin",
  superAdminAgencies: "/nuavantra-admin/agencies",
  superAdminAgency: "/nuavantra-admin/agencies/:agencyId",
  superAdminUsers: "/nuavantra-admin/users",
  superAdminAnnouncements: "/nuavantra-admin/announcements",
  superAdminAudit: "/nuavantra-admin/audit",
  superAdminSettings: "/nuavantra-admin/settings",
  privacy: "/privacy",
  terms: "/terms"
} as const;

export function homeForRole(role: Role | null | undefined): string {
  switch (role) {
    case "agencyAdmin":
      return ROUTES.admin;
    case "employee":
      return ROUTES.employee;
    case "superAdmin":
      return ROUTES.superAdmin;
    default:
      return ROUTES.landing;
  }
}

export function loginPageForRole(role: Role | null | undefined): string {
  switch (role) {
    case "employee":
      return ROUTES.employeeLogin;
    case "superAdmin":
      return ROUTES.superAdminLogin;
    default:
      return ROUTES.adminLogin;
  }
}

import { describe, expect, it } from "vitest";
import { homeForRole, loginPageForRole, ROUTES } from "@/lib/routes";

describe("role routing", () => {
  it("maps each role to its dashboard", () => {
    expect(homeForRole("agencyAdmin")).toBe("/admin");
    expect(homeForRole("employee")).toBe("/employee");
    expect(homeForRole("superAdmin")).toBe("/nuavantra-admin");
    expect(homeForRole(null)).toBe("/");
    expect(homeForRole(undefined)).toBe("/");
  });

  it("maps roles to their dedicated login pages", () => {
    expect(loginPageForRole("employee")).toBe("/employee-login");
    expect(loginPageForRole("superAdmin")).toBe("/nuavantra-admin/login");
    expect(loginPageForRole("agencyAdmin")).toBe("/admin-login");
    expect(loginPageForRole(null)).toBe("/admin-login");
  });

  it("keeps the super admin login unlinked from public routes", () => {
    expect(ROUTES.superAdminLogin).toBe("/nuavantra-admin/login");
  });
});

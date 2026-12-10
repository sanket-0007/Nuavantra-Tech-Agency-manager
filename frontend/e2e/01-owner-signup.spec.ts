import { expect, test } from "@playwright/test";
import { expectDashboard, OWNER_PASSWORD, signupOwner } from "./helpers";

/**
 * Owner signup → email verification (real Auth-emulator inbox) → agency
 * registration → admin dashboard with real backend data.
 */
test("owner can sign up, verify email, and land in the agency dashboard", async ({ page }) => {
  const email = await signupOwner(page);
  expect(email).toMatch(/@e2e\.nuavantra\.dev$/);
  await expectDashboard(page);

  // Dashboard shell shows the signed-in agency workspace + owner identity.
  await expect(page.getByRole("banner")).toContainText(/E2E Agency/);
  await expect(page.getByRole("banner")).toContainText(/EO|Owner/i);

  // /auth/me resolves against the real backend (register-agency created the agency).
  await page.goto("/admin");
  await expectDashboard(page);

  // Reload keeps the session (ID token persisted by the SDK).
  await page.reload();
  await expectDashboard(page);

  // Logout via the account menu → login page accepts the credentials again.
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: /Sign out/i }).click();
  await page.waitForURL((u) => u.pathname === "/", { timeout: 30_000 });
  await page.goto("/admin-login");
  await page.locator("#agencyAdmin-email").fill(email);
  await page.locator("#agencyAdmin-password").fill(OWNER_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expectDashboard(page);
});

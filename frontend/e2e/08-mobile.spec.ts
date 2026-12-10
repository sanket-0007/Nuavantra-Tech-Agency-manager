import { expect, test } from "@playwright/test";
import { EMPLOYEE_PASSWORD, createInviteLink, expectDashboard, findVerificationLink, signupOwner,
  uniqueEmail
} from "./helpers";

/**
 * Mobile-viewport flow (Pixel 7): owner invites, employee joins, bottom tab
 * bar navigation, swipeable Kanban, presence toggle — all on a phone screen.
 */
test("employee mobile flow: tab bar, kanban, presence", async ({ page }) => {
  const empEmail = uniqueEmail("employee");
  test.setTimeout(180_000);
  await signupOwner(page);
  await expectDashboard(page);
  const joinUrl = await createInviteLink(page, empEmail);

  // Owner signs out so the employee can take over this mobile browser.
  await page.getByRole("button", { name: "Account menu" }).click();
  await page.getByRole("menuitem", { name: /Sign out/i }).click();
  await page.waitForURL((u) => u.pathname === "/", { timeout: 30_000 });

  // Employee joins (same mobile context).
  await page.goto(joinUrl);
  await page.locator("#join-name").fill("Mobile Employee");
  await page.locator("#join-email").fill(empEmail);
  await page.locator("#join-password").fill(EMPLOYEE_PASSWORD);
  await page.locator("#join-confirm").fill(EMPLOYEE_PASSWORD);
  await page.getByRole("button", { name: "Create account & join" }).click();
  await page.waitForURL(/verify-email/, { timeout: 30_000 });
  const link = await findVerificationLink(page, empEmail);
  await page.goto(link).catch(() => {});
  await page.waitForTimeout(1500);
  await page.goto(joinUrl);
  await page.getByRole("button", { name: "Accept invite & join" }).click();
  await page.waitForURL((u) => u.pathname.startsWith("/employee"), { timeout: 30_000 });
  await expectDashboard(page);

  // Bottom tab bar is visible on a phone (sm:hidden).
  const tabBar = page.getByRole("navigation", { name: "Employee sections" });
  await expect(tabBar).toBeVisible();

  // Tab navigation: Clients → Tasks (swipeable board) → Home.
  await tabBar.getByRole("link", { name: "Clients" }).click();
  await expect(page).toHaveURL(/\/employee\/clients/);
  await expectDashboard(page);

  await tabBar.getByRole("link", { name: "Tasks" }).click();
  await expect(page).toHaveURL(/\/employee\/tasks/);
  const board = page.getByTestId("kanban-scroller");
  await expect(board).toBeVisible();
  // The board scrolls horizontally on a phone.
  const scrolls = await board.evaluate((el) => el.scrollWidth > el.clientWidth);
  expect(scrolls).toBe(true);

  await tabBar.getByRole("link", { name: "Home" }).click();
  await expect(page).toHaveURL(/\/employee$/);
  await expectDashboard(page);

  // Presence toggle works with a big touch target on mobile.
  const workingBtn = page.getByRole("button", { name: /Working/ });
  await expect(workingBtn).toBeVisible();
  await workingBtn.click();
  await expect(page.getByText(/working|checked in/i).first()).toBeVisible({ timeout: 30_000 });
});

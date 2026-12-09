import { expect, test } from "@playwright/test";
import {
  EMPLOYEE_PASSWORD,
  expectDashboard,
  findVerificationLink,
  signupOwner,
  uniqueEmail
} from "./helpers";

/** Owner creates an invite; the invited employee joins with a verified email. */
test("invite → employee joins the workspace with email verification", async ({ page, browser }) => {
  const empEmail = uniqueEmail("employee");
  await signupOwner(page);
  await expectDashboard(page);

  // Owner creates an invite from the dashboard panel.
  await page.locator("#invite-email").fill(empEmail);
  await page.locator("#invite-role").selectOption({ index: 1 });
  await page.getByRole("button", { name: "Create invite" }).click();
  const joinCode = page.locator("code", { hasText: "/join/" });
  await expect(joinCode).toBeVisible();
  const joinUrl = (await joinCode.innerText()).trim();
  expect(joinUrl).toContain("/join/");

  // The invited employee signs up through the join link in a fresh context.
  const empContext = await browser.newContext();
  const empPage = await empContext.newPage();
  await empPage.goto(joinUrl);
  await empPage.locator("#join-name").fill("E2E Employee");
  await empPage.locator("#join-email").fill(empEmail);
  await empPage.locator("#join-password").fill(EMPLOYEE_PASSWORD);
  await empPage.locator("#join-confirm").fill(EMPLOYEE_PASSWORD);
  await empPage.getByRole("button", { name: "Create account & join" }).click();
  await empPage.waitForURL(/verify-email/, { timeout: 30_000 });

  // Real verification through the auth-emulator inbox.
  const link = await findVerificationLink(empPage, empEmail);
  await empPage.goto(link).catch(() => {});
  await empPage.waitForTimeout(1500);

  // Back on the join link: accept the invite (claims are written here).
  await empPage.goto(joinUrl);
  await empPage.getByRole("button", { name: "Accept invite & join" }).click();
  await empPage.waitForURL((u) => u.pathname.startsWith("/employee"), { timeout: 30_000 });
  await expectDashboard(empPage);

  // Employee workspace loads real data from the backend.
  await empPage.goto("/employee/tasks");
  await expectDashboard(empPage);
  await empContext.close();

  // Owner sees the new member on the Employees page.
  await page.goto("/admin/employees");
  await expectDashboard(page);
  await expect(page.getByRole("main")).toContainText(empEmail, { timeout: 30_000 });
});

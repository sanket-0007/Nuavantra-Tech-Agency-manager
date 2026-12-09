import { expect, test } from "@playwright/test";
import {
  SUPERADMIN_EMAIL,
  SUPERADMIN_PASSWORD,
  expectDashboard,
  loginAs,
  readSuperadminSecret,
  signupOwner,
  totpCode
} from "./helpers";

/**
 * Platform super admin: TOTP 2FA gate, manual approval flow (pending →
 * approve → suspend → blocked), platform announcements inside an agency
 * dashboard, and a real PDF render of a platform screen.
 */
test("super admin: TOTP, approve/suspend flow, announcements, PDF", async ({ page, browser }) => {
  // --- Sign in with mandatory TOTP ----------------------------------------
  await loginAs(page, "superAdmin", SUPERADMIN_EMAIL, SUPERADMIN_PASSWORD);
  const codeInput = page.locator("#mfa-code");
  await expect(codeInput).toBeVisible({ timeout: 30_000 });
  await codeInput.fill(totpCode(readSuperadminSecret()));
  await page.getByRole("button", { name: "Verify" }).click();
  await page.waitForURL((u) => u.pathname.startsWith("/nuavantra-admin"), { timeout: 30_000 });
  await expectDashboard(page);
  await expect(page.getByRole("main")).toContainText("Platform overview");

  // --- Turn on manual approval --------------------------------------------
  await page.goto("/nuavantra-admin/settings");
  const approvalSwitch = page.getByRole("switch", { name: "Manual agency approval" });
  await expect(approvalSwitch).toBeVisible();
  if ((await approvalSwitch.getAttribute("aria-checked")) !== "true") {
    await approvalSwitch.click();
    await expect(page.getByText("Saved.")).toBeVisible({ timeout: 20_000 });
  }

  // --- New owner signs up → pending state ---------------------------------
  const pendingAgency = `Pending Agency ${Date.now()}`;
  const owner2 = `owner2+${Date.now()}@e2e.nuavantra.dev`;
  const owner2Context = await browser.newContext();
  const owner2Page = await owner2Context.newPage();
  await signupOwner(owner2Page, {
    email: owner2,
    password: "E2eOwner2Passw0rd!xyz",
    agency: pendingAgency
  });
  await expect(owner2Page.getByText("Your agency is awaiting approval")).toBeVisible({
    timeout: 30_000
  });

  // --- Approve from the platform panel ------------------------------------
  await page.goto("/nuavantra-admin/agencies");
  const pendingRow = page.getByRole("row").filter({ hasText: pendingAgency });
  await expect(pendingRow).toBeVisible({ timeout: 30_000 });
  await pendingRow.getByRole("button", { name: "Approve" }).click();
  await expect(pendingRow.getByText("active")).toBeVisible({ timeout: 30_000 });

  // Owner's workspace opens after approval.
  await owner2Page.reload();
  await expectDashboard(owner2Page);

  // --- Suspend → owner is blocked immediately ------------------------------
  await page.goto("/nuavantra-admin/agencies");
  const activeRow = page.getByRole("row").filter({ hasText: pendingAgency });
  await expect(activeRow).toBeVisible();
  await activeRow.getByRole("button", { name: "Suspend" }).click();
  await expect(activeRow.getByText("suspended")).toBeVisible({ timeout: 30_000 });

  await owner2Page.reload();
  await expect(owner2Page.getByText("This workspace is paused")).toBeVisible({ timeout: 30_000 });

  // Cleanup: manual approval back off for later runs.
  await page.goto("/nuavantra-admin/settings");
  console.log("CLEANUP url:", page.url(), "body:", (await page.locator("body").innerText()).slice(0, 200).replace(/\n/g, " | "));
  const offSwitch = page.getByRole("switch", { name: "Manual agency approval" });
  await expect(offSwitch).toBeVisible();
  if ((await offSwitch.getAttribute("aria-checked")) === "true") {
    await offSwitch.click();
    await expect(page.getByText("Saved.")).toBeVisible({ timeout: 20_000 });
  }

  // --- Announcement visible inside a fresh agency dashboard ----------------
  const annTitle = `E2E Notice ${Date.now()}`;
  await page.goto("/nuavantra-admin/announcements");
  await page.locator("#ann-title").fill(annTitle);
  await page.locator("#ann-body").fill("Published by the Playwright e2e suite.");
  await page.getByRole("button", { name: "Publish" }).click();
  await expect(page.getByText(annTitle).first()).toBeVisible({ timeout: 30_000 });

  const owner3 = `owner3+${Date.now()}@e2e.nuavantra.dev`;
  const owner3Context = await browser.newContext();
  const owner3Page = await owner3Context.newPage();
  await signupOwner(owner3Page, { email: owner3, agency: `Notice Agency ${Date.now()}` });
  await expectDashboard(owner3Page);
  await expect(owner3Page.getByTestId("platform-notices")).toContainText(annTitle, {
    timeout: 30_000
  });

  // --- Render an actual PDF of a platform screen --------------------------
  await page.goto("/nuavantra-admin/agencies");
  await expect(page.getByRole("row").first()).toBeVisible();
  const pdfPath = "e2e-report/platform-agencies.pdf";
  await page.pdf({ path: pdfPath, format: "A4" });
  const { readFileSync } = await import("node:fs");
  const pdf = readFileSync(pdfPath);
  expect(pdf.subarray(0, 5).toString("latin1")).toBe("%PDF-");
  expect(pdf.byteLength).toBeGreaterThan(5_000);

  await owner2Context.close();
  await owner3Context.close();
});
